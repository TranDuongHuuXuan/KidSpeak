"""Học thử cho khách (không cần đăng nhập).

- Nội dung: bài học đã duyệt & đang mở (giống "Chủ đề học tập" của học sinh). Admin chọn chủ đề mở cho
  khách, số từ mỗi chủ đề và số lượt chấm / ngày (Cấu hình hệ thống › guest_learning); chưa chọn thì mở
  GUEST_DEFAULT_TOPICS chủ đề đầu tiên. Chủ đề còn lại hiện khóa.
- Chấm điểm thật bằng AI service (dùng chung bộ diễn giải với học sinh) nhưng KHÔNG lưu kết quả;
  mỗi IP có giới hạn lượt chấm / 24 giờ để máy chấm không quá tải.
- Mỗi lượt chấm trả kèm "biên nhận" đã ký HMAC (từ, điểm, thời điểm). Trình duyệt giữ biên nhận;
  khi khách đăng ký / đăng nhập học sinh, biên nhận được gửi lên để lưu tiến độ vào tài khoản —
  chữ ký ngăn việc tự sửa điểm.
- Thống kê (Admin): mỗi lượt chấm / lượt lưu vào tài khoản ghi một dòng guest_learning_events
  (mã khách ngẫu nhiên do trình duyệt tạo, không lưu bản ghi âm hay thông tin cá nhân).
"""
import base64
import hashlib
import hmac
import json
import logging
import math
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config.config import settings
from app.core.rate_limiter import RateLimiter
from app.models.guest_learning_event import EVENT_IMPORT, EVENT_SCORE, GuestLearningEvent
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
from app.service.system_settings_service import GUEST_DEFAULT_TOPICS, system_settings_service
from app.service.tts_service import vocabulary_audio_fields
from app.utils.vietnamese_syllable import analyze_word

logger = logging.getLogger("kidspeak.guest_learning")

RECEIPT_MAX_AGE_SECONDS = 30 * 24 * 60 * 60
MAX_IMPORT_RECEIPTS = 200
STATS_PERIODS = (7, 30, 90)
_GUEST_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")

# Giới hạn lượt chấm theo IP; `limit` được đặt lại theo cấu hình của Admin trước mỗi lần dùng.
guest_score_limiter = RateLimiter(limit=15, window_seconds=24 * 60 * 60)


class GuestLearningError(Exception):
    def __init__(self, status_code: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = extra


def guest_key(guest_id: str | None, client_key: str) -> str:
    """Mã khách: id ngẫu nhiên trình duyệt gửi lên, nếu không có thì băm IP (không lưu IP gốc)."""
    if guest_id and _GUEST_ID_RE.match(guest_id):
        return f"g:{guest_id}"
    digest = hashlib.sha256(f"{settings.secret_key}:{client_key or 'unknown'}".encode("utf-8")).hexdigest()
    return f"ip:{digest[:32]}"


def _utcnow() -> datetime:
    """Giờ UTC dạng naive (cùng kiểu cột DB). Test có thể thay hàm này."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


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

    # ── Cấu hình ────────────────────────────────────────────────────────────
    @staticmethod
    def _config(db: Session) -> dict:
        return system_settings_service.safe_config(db)["guest_learning"]

    @staticmethod
    def _quota(cfg: dict, client_key: str) -> dict:
        guest_score_limiter.limit = cfg["daily_scores"]
        return {"limit": cfg["daily_scores"], "remaining": guest_score_limiter.remaining(client_key or "unknown")}

    def quota(self, db: Session, client_key: str) -> dict:
        return self._quota(self._config(db), client_key)

    # ── Nội dung học thử ────────────────────────────────────────────────────
    @staticmethod
    def open_lessons(db: Session) -> list[Lesson]:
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

    def _catalog(self, db: Session, cfg: dict) -> tuple[list[Lesson], set[int]]:
        """(bài theo thứ tự hiển thị: chủ đề mở trước, theo thứ tự Admin chọn; id các chủ đề mở)."""
        lessons = self.open_lessons(db)
        by_id = {lesson.id: lesson for lesson in lessons}
        free = [by_id[lesson_id] for lesson_id in cfg["lesson_ids"] if lesson_id in by_id]
        if not free:
            free = lessons[:GUEST_DEFAULT_TOPICS]
        free_ids = {lesson.id for lesson in free}
        return free + [lesson for lesson in lessons if lesson.id not in free_ids], free_ids

    def free_lesson_ids(self, db: Session) -> list[int]:
        ordered, free_ids = self._catalog(db, self._config(db))
        return [lesson.id for lesson in ordered if lesson.id in free_ids]

    def _image(self, object_key: str | None) -> str | None:
        if not object_key:
            return None
        try:
            return self.lessons._image_url(object_key)
        except Exception:  # noqa: BLE001 — thiếu ảnh không làm hỏng trang
            logger.warning("Could not sign guest image %s", object_key)
            return None

    def _word_counts(self, db: Session, lesson_ids: list[int]) -> dict[int, int]:
        if not lesson_ids:
            return {}
        rows = (
            db.query(Vocabulary.lesson_id, func.count(Vocabulary.id))
            .filter(Vocabulary.lesson_id.in_(lesson_ids), Vocabulary.approval_status == "approved")
            .group_by(Vocabulary.lesson_id)
            .all()
        )
        return {lesson_id: count for lesson_id, count in rows}

    def list_topics(self, db: Session, client_key: str = "") -> dict:
        cfg = self._config(db)
        ordered, free_ids = self._catalog(db, cfg)
        counts = self._word_counts(db, [lesson.id for lesson in ordered])
        topics = []
        for lesson in ordered:
            word_count = counts.get(lesson.id, 0)
            free = lesson.id in free_ids
            topics.append({
                "id": lesson.id,
                "title": lesson.title,
                "description": lesson.description,
                "level": lesson.level,
                "category_name": lesson.category.name if lesson.category else None,
                "image": self._image(lesson.image) or self._image(lesson.category.image if lesson.category else None),
                "word_count": word_count,
                "free": free,
                "free_word_count": min(word_count, cfg["words_per_topic"]) if free else 0,
            })
        return {"topics": topics, "quota": self._quota(cfg, client_key)}

    def topic_detail(self, db: Session, lesson_id: int, client_key: str = "") -> dict:
        cfg = self._config(db)
        ordered, free_ids = self._catalog(db, cfg)
        lesson = next((item for item in ordered if item.id == lesson_id), None)
        if lesson is None:
            raise GuestLearningError(404, "TOPIC_NOT_FOUND", "Không tìm thấy chủ đề học thử.")
        if lesson.id not in free_ids:
            raise GuestLearningError(
                403, "TOPIC_LOCKED", "Chủ đề này dành cho học sinh. Bé đăng ký miễn phí để mở khóa nhé!",
                title=lesson.title,
            )
        words = self._approved_words(db, lesson.id)
        limit = cfg["words_per_topic"]
        return {
            "id": lesson.id,
            "title": lesson.title,
            "description": lesson.description,
            "level": lesson.level,
            "category_name": lesson.category.name if lesson.category else None,
            "image": self._image(lesson.image),
            "words": [self._word_data(vocab) for vocab in words[:limit]],
            "locked_word_count": max(0, len(words) - limit),
            "quota": self._quota(cfg, client_key),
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

    def _guest_word(self, db: Session, cfg: dict, vocabulary_id: int) -> Vocabulary:
        """Chỉ những từ đang mở cho khách mới được chấm."""
        vocab = db.get(Vocabulary, vocabulary_id)
        _, free_ids = self._catalog(db, cfg)
        if vocab is None or vocab.lesson_id not in free_ids:
            raise GuestLearningError(404, "WORD_NOT_AVAILABLE", "Từ này không nằm trong phần học thử.")
        allowed = [word.id for word in self._approved_words(db, vocab.lesson_id)[:cfg["words_per_topic"]]]
        if vocab.id not in allowed:
            raise GuestLearningError(404, "WORD_NOT_AVAILABLE", "Từ này không nằm trong phần học thử.")
        return vocab

    # ── Chấm điểm ──────────────────────────────────────────────────────────
    async def score(self, db: Session, vocabulary_id: int, filename: str, content_type: str, data: bytes,
                    client_key: str = "", guest_id: str | None = None) -> dict:
        key = client_key or "unknown"
        cfg = self._config(db)
        vocab = self._guest_word(db, cfg, vocabulary_id)
        guest_score_limiter.limit = cfg["daily_scores"]
        wait = guest_score_limiter.retry_after(key)
        if wait is not None:
            hours = max(1, math.ceil(wait / 3600))
            raise GuestLearningError(
                429, "GUEST_QUOTA_EXCEEDED",
                f"Bé đã dùng hết {cfg['daily_scores']} lượt chấm thử hôm nay. "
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
        self._record(db, GuestLearningEvent(
            event=EVENT_SCORE, guest_key=guest_key(guest_id, client_key),
            lesson_id=vocab.lesson_id, vocabulary_id=vocab.id, score=result["overall"],
        ))
        return {
            "vocabulary_id": vocab.id,
            "word": vocab.word,
            **result,
            "receipt": make_receipt(vocab.id, result["overall"], parts, _now_ts()),
            "quota": self._quota(cfg, key),
        }

    @staticmethod
    def _record(db: Session, event: GuestLearningEvent) -> None:
        """Ghi sự kiện thống kê; lỗi ghi không làm hỏng lượt học của bé."""
        try:
            event.created_at = _utcnow()
            db.add(event)
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
            logger.warning("Could not record guest learning event %s", event.event)

    # ── Lưu tiến độ học thử vào tài khoản học sinh ──────────────────────────
    def import_progress(self, db: Session, student: User, receipts: list[str], guest_id: str | None = None) -> dict:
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
            db.add(GuestLearningEvent(
                event=EVENT_IMPORT, guest_key=guest_key(guest_id, f"user:{student.id}"),
                user_id=student.id, score=len(items), created_at=_utcnow(),
            ))
            db.commit()
        except Exception:
            db.rollback()
            raise
        words = [
            row.word for row in db.query(Vocabulary.word).filter(Vocabulary.id.in_([i["vocabulary_id"] for i in items]))
        ]
        logger.info("Imported %s guest practice results for student id=%s", len(items), student.id)
        return {"imported": len(items), "words": words}

    # ── Thống kê cho Admin ─────────────────────────────────────────────────
    def admin_lessons(self, db: Session) -> list[dict]:
        """Bài học chọn được làm chủ đề học thử."""
        lessons = self.open_lessons(db)
        counts = self._word_counts(db, [lesson.id for lesson in lessons])
        return [
            {
                "id": lesson.id,
                "title": lesson.title,
                "category_name": lesson.category.name if lesson.category else None,
                "level": lesson.level,
                "word_count": counts.get(lesson.id, 0),
            }
            for lesson in lessons
        ]

    def stats(self, db: Session, days: int = 30) -> dict:
        days = days if days in STATS_PERIODS else 30
        now = _utcnow()
        today = now.date()
        start_day = today - timedelta(days=days - 1)
        since = datetime.combine(start_day, datetime.min.time())
        rows = (
            db.query(GuestLearningEvent)
            .filter(GuestLearningEvent.created_at >= since)
            .order_by(GuestLearningEvent.created_at)
            .all()
        )
        scores = [row for row in rows if row.event == EVENT_SCORE]
        imports = [row for row in rows if row.event == EVENT_IMPORT]
        guests = {row.guest_key for row in scores}
        imported_keys = {row.guest_key for row in imports}
        # Khách đã học thử (bất kỳ lúc nào) rồi lưu kết quả vào tài khoản trong kỳ.
        ever_scored = {
            key for (key,) in db.query(GuestLearningEvent.guest_key)
            .filter(GuestLearningEvent.event == EVENT_SCORE, GuestLearningEvent.guest_key.in_(imported_keys))
            .distinct()
        } if imported_keys else set()
        converted = len(imported_keys & ever_scored)

        daily = {start_day + timedelta(days=offset): {"scores": 0, "guests": set(), "signups": 0}
                 for offset in range(days)}
        for row in rows:
            bucket = daily.get(row.created_at.date())
            if bucket is None:
                continue
            if row.event == EVENT_SCORE:
                bucket["scores"] += 1
                bucket["guests"].add(row.guest_key)
            elif row.event == EVENT_IMPORT:
                bucket["signups"] += 1

        per_lesson: dict[int, list[int]] = defaultdict(list)
        lesson_guests: dict[int, set[str]] = defaultdict(set)
        for row in scores:
            if row.lesson_id is not None:
                per_lesson[row.lesson_id].append(row.score or 0)
                lesson_guests[row.lesson_id].add(row.guest_key)
        titles = {
            lesson.id: lesson.title
            for lesson in db.query(Lesson).filter(Lesson.id.in_(list(per_lesson)))
        } if per_lesson else {}
        top_topics = sorted(
            (
                {
                    "lesson_id": lesson_id,
                    "title": titles.get(lesson_id, f"Bài #{lesson_id}"),
                    "scores": len(values),
                    "guests": len(lesson_guests[lesson_id]),
                    "average_score": round(sum(values) / len(values), 1),
                }
                for lesson_id, values in per_lesson.items()
            ),
            key=lambda item: (-item["scores"], item["lesson_id"]),
        )[:5]

        return {
            "days": days,
            "scores": len(scores),
            "guests": len(guests),
            "converted": converted,
            "imports": len(imports),
            "conversion_rate": min(100.0, round(converted / len(guests) * 100, 1)) if guests else 0.0,
            "average_score": round(sum(row.score or 0 for row in scores) / len(scores), 1) if scores else None,
            "daily": [
                {"date": day.isoformat(), "scores": item["scores"], "guests": len(item["guests"]),
                 "signups": item["signups"]}
                for day, item in daily.items()
            ],
            "top_topics": top_topics,
        }


guest_learning_service = GuestLearningService()
