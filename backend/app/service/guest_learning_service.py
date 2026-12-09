"""Học thử cho khách (không cần đăng nhập).

- Nội dung: bài học đã duyệt & đang mở (giống "Chủ đề học tập" của học sinh). Mở miễn phí
  GUEST_FREE_TOPICS chủ đề đầu tiên, mỗi chủ đề GUEST_WORDS_PER_TOPIC từ đầu; phần còn lại hiện khóa.
- Chấm điểm thật bằng AI service (dùng chung bộ diễn giải với học sinh) nhưng KHÔNG lưu DB;
  mỗi IP được GUEST_DAILY_SCORES lượt chấm / 24 giờ để máy chấm không quá tải.
- Mỗi lượt chấm trả kèm "biên nhận" đã ký HMAC (từ, điểm, thời điểm). Trình duyệt giữ biên nhận;
  khi khách đăng ký / đăng nhập học sinh, biên nhận được gửi lên để lưu tiến độ vào tài khoản —
  chữ ký ngăn việc tự sửa điểm.
"""
import base64
import hashlib
import hmac
import json
import logging
import math
import time
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config.config import settings
from app.core.rate_limiter import RateLimiter
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.service.learning_path_progress_service import learning_path_progress_service
from app.service.lesson_service import lesson_service
from app.service.pronunciation_scoring_service import (
    PronunciationError,
    interpret_ai_result,
    pronunciation_scoring_service,
    validate_recording,
)
from app.service.tts_service import vocabulary_audio_fields
from app.utils.vietnamese_syllable import analyze_word

logger = logging.getLogger("kidspeak.guest_learning")

GUEST_FREE_TOPICS = 3
GUEST_WORDS_PER_TOPIC = 5
GUEST_DAILY_SCORES = 15
RECEIPT_MAX_AGE_SECONDS = 30 * 24 * 60 * 60
MAX_IMPORT_RECEIPTS = GUEST_FREE_TOPICS * GUEST_WORDS_PER_TOPIC * 4

guest_score_limiter = RateLimiter(limit=GUEST_DAILY_SCORES, window_seconds=24 * 60 * 60)


class GuestLearningError(Exception):
    def __init__(self, status_code: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = extra


# ── Biên nhận điểm ───────────────────────────────────────────────────────────
def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload: str) -> str:
    message = f"guest-receipt:{payload}".encode("utf-8")
    return hmac.new(settings.secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()


def make_receipt(vocabulary_id: int, overall: int, parts: dict, at: int) -> str:
    body = {"v": vocabulary_id, "s": overall, "i": parts.get("initial"), "f": parts.get("final"),
            "t": parts.get("tone"), "at": at}
    payload = _b64(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    return f"{payload}.{_sign(payload)}"


def read_receipt(receipt: str, now: int) -> dict | None:
    """Biên nhận hợp lệ → dict; sai chữ ký / hết hạn / hỏng → None."""
    try:
        payload, signature = receipt.split(".", 1)
        if not hmac.compare_digest(signature, _sign(payload)):
            return None
        body = json.loads(_unb64(payload))
        at = int(body["at"])
        score = int(body["s"])
        if not 0 <= score <= 100 or at > now + 300 or now - at > RECEIPT_MAX_AGE_SECONDS:
            return None
        return {"vocabulary_id": int(body["v"]), "overall": score, "initial": body.get("i"),
                "final": body.get("f"), "tone": body.get("t"), "at": at}
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def _now_ts() -> int:
    """Thời điểm hiện tại (giây). Test có thể thay hàm này."""
    return int(time.time())


class GuestLearningService:
    def __init__(self, scoring=pronunciation_scoring_service, progress=learning_path_progress_service,
                 lessons=lesson_service):
        self.scoring = scoring
        self.progress = progress
        self.lessons = lessons

    # ── Nội dung học thử ────────────────────────────────────────────────────
    @staticmethod
    def _open_lessons(db: Session) -> list[Lesson]:
        """Bài đã duyệt & đang mở, có ít nhất một từ đã duyệt; thứ tự như danh mục → bài."""
        has_word = (
            db.query(Vocabulary.id)
            .filter(Vocabulary.lesson_id == Lesson.id, Vocabulary.approval_status == "approved")
            .exists()
        )
        return (
            db.query(Lesson)
            .outerjoin(LessonCategory, LessonCategory.id == Lesson.category_id)
            .filter(Lesson.approval_status == "approved", Lesson.is_active.is_(True), has_word)
            .order_by(
                func.coalesce(LessonCategory.order, 0), Lesson.category_id,
                func.coalesce(Lesson.order, 0), Lesson.id,
            )
            .all()
        )

    @staticmethod
    def _approved_words(db: Session, lesson_id: int) -> list[Vocabulary]:
        return (
            db.query(Vocabulary)
            .filter(Vocabulary.lesson_id == lesson_id, Vocabulary.approval_status == "approved")
            .order_by(func.coalesce(Vocabulary.order, 0), Vocabulary.id)
            .all()
        )

    def free_lesson_ids(self, db: Session) -> list[int]:
        return [lesson.id for lesson in self._open_lessons(db)[:GUEST_FREE_TOPICS]]

    def _image(self, object_key: str | None) -> str | None:
        if not object_key:
            return None
        try:
            return self.lessons._image_url(object_key)
        except Exception:  # noqa: BLE001 — thiếu ảnh không làm hỏng trang
            logger.warning("Could not sign guest image %s", object_key)
            return None

    def list_topics(self, db: Session, client_key: str = "") -> dict:
        topics = []
        for index, lesson in enumerate(self._open_lessons(db)):
            word_count = (
                db.query(func.count(Vocabulary.id))
                .filter(Vocabulary.lesson_id == lesson.id, Vocabulary.approval_status == "approved")
                .scalar()
            ) or 0
            free = index < GUEST_FREE_TOPICS
            topics.append({
                "id": lesson.id,
                "title": lesson.title,
                "description": lesson.description,
                "level": lesson.level,
                "category_name": lesson.category.name if lesson.category else None,
                "image": self._image(lesson.image) or self._image(lesson.category.image if lesson.category else None),
                "word_count": word_count,
                "free": free,
                "free_word_count": min(word_count, GUEST_WORDS_PER_TOPIC) if free else 0,
            })
        return {"topics": topics, "quota": self.quota(client_key)}

    def topic_detail(self, db: Session, lesson_id: int, client_key: str = "") -> dict:
        lessons = self._open_lessons(db)
        index = next((i for i, lesson in enumerate(lessons) if lesson.id == lesson_id), None)
        if index is None:
            raise GuestLearningError(404, "TOPIC_NOT_FOUND", "Không tìm thấy chủ đề học thử.")
        lesson = lessons[index]
        if index >= GUEST_FREE_TOPICS:
            raise GuestLearningError(
                403, "TOPIC_LOCKED", "Chủ đề này dành cho học sinh. Bé đăng ký miễn phí để mở khóa nhé!",
                title=lesson.title,
            )
        words = self._approved_words(db, lesson.id)
        return {
            "id": lesson.id,
            "title": lesson.title,
            "description": lesson.description,
            "level": lesson.level,
            "category_name": lesson.category.name if lesson.category else None,
            "image": self._image(lesson.image),
            "words": [self._word_data(vocab) for vocab in words[:GUEST_WORDS_PER_TOPIC]],
            "locked_word_count": max(0, len(words) - GUEST_WORDS_PER_TOPIC),
            "quota": self.quota(client_key),
        }

    def _word_data(self, vocab: Vocabulary) -> dict:
        audio = vocabulary_audio_fields(vocab, self.lessons.media)
        return {
            "id": vocab.id,
            "word": vocab.word,
            "pronunciation": vocab.pronunciation,
            "image_url": self.lessons.vocab_image_url(vocab),
            "normal_audio_url": audio["normal_audio_url"],
            "spelling_audio_url": audio["spelling_audio_url"],
            "syllables": analyze_word(vocab.word),
        }

    def _guest_word(self, db: Session, vocabulary_id: int) -> Vocabulary:
        """Chỉ những từ đang mở cho khách mới được chấm."""
        vocab = db.get(Vocabulary, vocabulary_id)
        if vocab is None or vocab.lesson_id not in self.free_lesson_ids(db):
            raise GuestLearningError(404, "WORD_NOT_AVAILABLE", "Từ này không nằm trong phần học thử.")
        allowed = [word.id for word in self._approved_words(db, vocab.lesson_id)[:GUEST_WORDS_PER_TOPIC]]
        if vocab.id not in allowed:
            raise GuestLearningError(404, "WORD_NOT_AVAILABLE", "Từ này không nằm trong phần học thử.")
        return vocab

    # ── Chấm điểm ──────────────────────────────────────────────────────────
    @staticmethod
    def quota(client_key: str) -> dict:
        return {"limit": GUEST_DAILY_SCORES, "remaining": guest_score_limiter.remaining(client_key or "unknown")}

    async def score(self, db: Session, vocabulary_id: int, filename: str, content_type: str, data: bytes,
                    client_key: str = "") -> dict:
        key = client_key or "unknown"
        vocab = self._guest_word(db, vocabulary_id)
        wait = guest_score_limiter.retry_after(key)
        if wait is not None:
            hours = max(1, math.ceil(wait / 3600))
            raise GuestLearningError(
                429, "GUEST_QUOTA_EXCEEDED",
                f"Bé đã dùng hết {GUEST_DAILY_SCORES} lượt chấm thử hôm nay. "
                f"Đăng ký miễn phí để luyện không giới hạn, hoặc quay lại sau khoảng {hours} giờ nhé!",
                retry_after=math.ceil(wait),
            )
        try:
            validate_recording(content_type, data)
            ai = await self.scoring.ai_client.score(vocab.word, filename, content_type, data)
        except PronunciationError as error:
            raise GuestLearningError(error.status_code, "SCORING_FAILED", error.message) from None

        # Chỉ tính lượt khi chấm thành công (máy chấm lỗi không làm mất lượt của bé).
        guest_score_limiter.check(key)
        result = interpret_ai_result(ai)
        parts = result.pop("parts")
        return {
            "vocabulary_id": vocab.id,
            "word": vocab.word,
            **result,
            "receipt": make_receipt(vocab.id, result["overall"], parts, _now_ts()),
            "quota": self.quota(key),
        }

    # ── Lưu tiến độ học thử vào tài khoản học sinh ──────────────────────────
    def import_progress(self, db: Session, student: User, receipts: list[str]) -> dict:
        now = _now_ts()
        best: dict[int, dict] = {}
        for receipt in receipts[:MAX_IMPORT_RECEIPTS]:
            item = read_receipt(receipt, now) if isinstance(receipt, str) else None
            if item is None:
                continue
            current = best.get(item["vocabulary_id"])
            if current is None or item["overall"] > current["overall"]:
                best[item["vocabulary_id"]] = item

        if best:
            open_ids = {
                row.id for row in
                db.query(Vocabulary.id)
                .join(Lesson, Lesson.id == Vocabulary.lesson_id)
                .filter(
                    Vocabulary.id.in_(best), Vocabulary.approval_status == "approved",
                    Lesson.approval_status == "approved", Lesson.is_active.is_(True),
                )
            }
            practiced = {
                row.vocabulary_id for row in
                db.query(PracticeDetail.vocabulary_id)
                .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
                .filter(PracticeSession.user_id == student.id, PracticeDetail.vocabulary_id.in_(best))
            }
            # Từ học sinh đã luyện trong tài khoản thì giữ nguyên, không chép đè.
            best = {vid: item for vid, item in best.items() if vid in open_ids and vid not in practiced}

        if not best:
            return {"imported": 0, "words": []}

        def as_dt(ts: int) -> datetime:
            return datetime.fromtimestamp(ts, timezone.utc).replace(tzinfo=None)

        items = sorted(best.values(), key=lambda item: item["at"])
        try:
            session = PracticeSession(
                user_id=student.id, started_at=as_dt(items[0]["at"]), ended_at=as_dt(items[-1]["at"]),
                total_score=round(sum(item["overall"] for item in items) / len(items), 2),
            )
            db.add(session)
            db.flush()
            for item in items:
                db.add(PracticeDetail(
                    session_id=session.id,
                    vocabulary_id=item["vocabulary_id"],
                    recording_url=None,
                    ai_transcription=None,
                    initial_consonant_score=item["initial"],
                    final_consonant_score=item["final"],
                    tone_score=item["tone"],
                    overall_score=float(item["overall"]),
                    created_at=as_dt(item["at"]),
                ))
            db.flush()
            for item in items:
                self.progress.on_practice_saved(db, student.id, item["vocabulary_id"])
            db.commit()
        except Exception:
            db.rollback()
            raise
        words = [
            row.word for row in db.query(Vocabulary.word).filter(Vocabulary.id.in_([i["vocabulary_id"] for i in items]))
        ]
        logger.info("Imported %s guest practice results for student id=%s", len(items), student.id)
        return {"imported": len(items), "words": words}


guest_learning_service = GuestLearningService()
