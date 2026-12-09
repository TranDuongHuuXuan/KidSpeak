"""Chấm phát âm thật qua AI service và lưu kết quả luyện tập.

Luồng: học sinh gửi bản ghi âm → kiểm tra từ vựng đang mở → gọi AI service POST /score
(wav2vec2 nghe ra chữ, so âm đầu / vần / thanh) → lưu practice_details → gọi
learning_path_progress_service.on_practice_saved() để cập nhật tiến độ bài học, lộ trình
và tự lên cấp → trả kết quả + thống kê của từ cho giao diện.

Bản ghi âm KHÔNG được lưu lại (dữ liệu giọng nói của trẻ em): chỉ gửi sang AI service để
chấm rồi bỏ; practice_details.recording_url để trống.
"""
import logging
from datetime import datetime, timedelta

import httpx
from sqlalchemy.orm import Session

from app.config.config import settings
from app.models.lesson import Lesson
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.service import expert_notification_service as expert_notify
from app.service.learning_path_progress_service import learning_path_progress_service

logger = logging.getLogger(__name__)

_SCORE_PATH = "/score"

TONE_LABELS = {
    "ngang": "thanh ngang", "huyen": "thanh huyền", "sac": "thanh sắc",
    "hoi": "thanh hỏi", "nga": "thanh ngã", "nang": "thanh nặng",
}
# Mô tả ngắn, dễ hiểu với trẻ: giọng đi thế nào
TONE_HINTS = {
    "ngang": "giữ giọng đều, không lên không xuống",
    "huyen": "hạ giọng xuống nhẹ nhàng",
    "sac": "đưa giọng lên cao",
    "hoi": "hạ giọng xuống rồi kéo lên",
    "nga": "đưa giọng lên, ngắt nhẹ rồi lên cao",
    "nang": "hạ giọng thấp và dừng gọn",
}


class PronunciationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def score_label(score: float) -> str:
    if score >= 90:
        return "Xuất sắc"
    if score >= 70:
        return "Tốt"
    if score >= settings.word_completed_min_score:
        return "Khá"
    return "Cần luyện thêm"


def _classification(score: int, heard_nothing: bool) -> str:
    if heard_nothing:
        return "Máy chưa nghe rõ, mình thử lại nhé!"
    if score >= 90:
        return "Xuất sắc! Con đọc rất chuẩn!"
    if score >= 70:
        return "Con đọc tốt lắm!"
    if score >= settings.word_completed_min_score:
        return "Gần đúng rồi, cố lên con!"
    return "Mình cùng luyện lại nhé!"


class AIScoringClient:
    """Gọi AI service. transport cho phép test thay bằng httpx.MockTransport."""

    def __init__(self, base_url: str | None = None, timeout: float | None = None,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.base_url = (base_url or settings.ai_service_url).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.ai_timeout_seconds
        self.transport = transport

    async def score(self, word: str, filename: str, content_type: str, data: bytes) -> dict:
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                response = await client.post(
                    f"{self.base_url}{_SCORE_PATH}",
                    data={"target_word": word},
                    files={"file": (filename or "recording.webm", data, content_type or "application/octet-stream")},
                )
        except httpx.TimeoutException as exc:
            raise PronunciationError("Máy chấm điểm đang bận, con thử lại sau ít phút nhé.", 504) from exc
        except httpx.TransportError as exc:
            logger.error("Cannot reach AI service at %s", self.base_url)
            raise PronunciationError(
                "Chưa kết nối được máy chấm điểm. Hãy bật AI service (cd ai && uvicorn app.main:app --port 8001).",
                503,
            ) from exc

        if response.status_code in (400, 413):
            # Lỗi do bản ghi (trống, quá ngắn, sai định dạng): báo lại cho học sinh
            raise PronunciationError(_detail(response) or "Bản ghi âm không hợp lệ.", 400)
        if response.status_code == 503:
            raise PronunciationError("Máy chấm điểm đang khởi động, con thử lại sau ít giây nhé.", 503)
        if response.status_code != 200:
            logger.error("AI service returned HTTP %s: %s", response.status_code, response.text[:300])
            raise PronunciationError("Máy chấm điểm gặp lỗi, con thử lại nhé.", 502)
        return response.json()


def _detail(response: httpx.Response) -> str | None:
    try:
        detail = response.json().get("detail")
    except ValueError:
        return None
    return detail if isinstance(detail, str) else None


def _syllables(ai: dict) -> list[dict]:
    rows = []
    for item in (ai.get("chi_tiet") or {}).get("theo_tu") or []:
        rows.append({
            "target": item.get("tu_chuan", ""),
            "heard": item.get("tu_doc", ""),
            "initial_target": item.get("am_dau_chuan", ""),
            "initial_heard": item.get("am_dau_doc", ""),
            "rhyme_target": item.get("van_chuan", ""),
            "rhyme_heard": item.get("van_doc", ""),
            "tone_target": item.get("thanh_chuan", "ngang"),
            "tone_heard": item.get("thanh_doc", "ngang"),
            "initial_ok": not item.get("loi_am_dau", False),
            "rhyme_ok": not item.get("loi_van", False),
            "tone_ok": not item.get("loi_thanh_dieu", False),
            # Chấm có ràng buộc trả điểm từng thành phần (0‒100); cách so chữ cũ thì không có
            "initial_score": item.get("diem_am_dau"),
            "rhyme_score": item.get("diem_van"),
            "tone_score": item.get("diem_thanh"),
        })
    return rows


def _component_scores(syllables: list[dict]) -> dict[str, int | None]:
    """Điểm từng thành phần của cả từ.

    - AI chấm có ràng buộc: trung bình điểm thành phần (0‒100) của các tiếng có thành phần đó.
    - AI so chữ (cách cũ): tỉ lệ tiếng đọc đúng thành phần đó.
    """

    def part(has_part, ok_key, score_key):
        relevant = [s for s in syllables if has_part(s)]
        if not relevant:
            return None
        scores = [s.get(score_key) for s in relevant]
        if all(score is not None for score in scores):
            return round(sum(scores) / len(scores))
        return round(100 * sum(1 for s in relevant if s[ok_key]) / len(relevant))

    return {
        "initial": part(lambda s: bool(s["initial_target"]), "initial_ok", "initial_score"),
        "final": part(lambda s: bool(s["rhyme_target"]), "rhyme_ok", "rhyme_score"),
        "tone": part(lambda s: True, "tone_ok", "tone_score"),
    }


def _feedback(syllables: list[dict], heard_nothing: bool) -> dict[str, str]:
    if heard_nothing:
        return {
            "strengths": "Con đã mạnh dạn thử đọc rồi đấy!",
            "improvement": "Máy chưa nghe thấy tiếng của con. Con đọc to, rõ và để micro gần hơn nhé.",
            "retry_guide": "Bấm nghe mẫu, đếm 1-2-3 rồi đọc thật to.",
            "suggestion": "Kiểm tra micro đã bật và cho phép trình duyệt dùng micro.",
        }
    wrong = [s for s in syllables if not (s["initial_ok"] and s["rhyme_ok"] and s["tone_ok"])]
    if not wrong:
        return {
            "strengths": "Con đọc đúng cả âm đầu, vần và thanh điệu. Giỏi quá!",
            "improvement": "Không có lỗi nào. Con thử đọc nhanh và tự nhiên hơn nhé.",
            "retry_guide": "Con có thể sang từ tiếp theo.",
            "suggestion": "Luyện thêm các từ khác trong chủ đề để nhớ lâu hơn.",
        }

    correct_parts = []
    if all(s["initial_ok"] for s in syllables):
        correct_parts.append("âm đầu")
    if all(s["rhyme_ok"] for s in syllables):
        correct_parts.append("vần")
    if all(s["tone_ok"] for s in syllables):
        correct_parts.append("thanh điệu")
    strengths = (
        f"Con đọc đúng {', '.join(correct_parts)} rồi."
        if correct_parts else "Con đã đọc hết từ, mình sửa từng phần nhé."
    )

    tips = []
    for s in wrong:
        word = s["target"]
        if not s["initial_ok"] and s["initial_target"]:
            heard = s["initial_heard"] or "(không nghe rõ)"
            tips.append(f"Tiếng “{word}” bắt đầu bằng âm “{s['initial_target']}”, con đọc thành “{heard}”.")
        if not s["rhyme_ok"] and s["rhyme_target"]:
            heard = s["rhyme_heard"] or "(không nghe rõ)"
            tips.append(f"Tiếng “{word}” có vần “{s['rhyme_target']}”, con đọc thành “{heard}”.")
        if not s["tone_ok"]:
            target_tone = s["tone_target"]
            tips.append(
                f"Tiếng “{word}” mang {TONE_LABELS.get(target_tone, target_tone)}: "
                f"{TONE_HINTS.get(target_tone, 'chú ý thanh điệu')}."
            )
    return {
        "strengths": strengths,
        "improvement": " ".join(tips[:3]),
        "retry_guide": "Nghe lại giọng đọc mẫu và bản đánh vần, rồi đọc chậm từng tiếng.",
        "suggestion": "Con đọc lại 2–3 lần, mỗi lần chú ý phần bị sai.",
    }


def validate_recording(content_type: str, data: bytes) -> None:
    """Kiểm tra bản ghi trước khi gửi AI (dùng chung cho học sinh và khách học thử)."""
    if not data:
        raise PronunciationError("Chưa có bản ghi âm.", 400)
    if len(data) > settings.practice_recording_max_bytes:
        raise PronunciationError("Bản ghi âm quá dài, con đọc ngắn gọn thôi nhé.", 413)
    if content_type and not (content_type.startswith("audio/") or content_type.startswith("video/webm")
                             or content_type == "application/octet-stream"):
        raise PronunciationError("File gửi lên không phải bản ghi âm.", 415)


COMPONENT_LABELS = {"initial": "Âm đầu", "final": "Phần vần", "tone": "Thanh điệu"}


def interpret_ai_result(ai: dict) -> dict:
    """Đổi phản hồi của AI service thành kết quả hiển thị (điểm, âm đầu / vần / thanh, nhận xét).

    Khóa "parts" chứa điểm thành phần thô (để lưu DB); bên gọi tự bỏ đi trước khi trả về client.
    """
    syllables = _syllables(ai)
    heard_nothing = not (ai.get("van_ban_nhan_dien") or "").strip()
    overall = int(max(0, min(100, round(float(ai.get("diem", 0))))))
    parts = _component_scores(syllables) if not heard_nothing else {"initial": 0, "final": 0, "tone": 0}
    return {
        "overall": overall,
        "label": "Chấm bằng AI",
        "classification": _classification(overall, heard_nothing),
        "components": [
            {"key": key, "label": COMPONENT_LABELS[key], "score": value}
            for key, value in parts.items() if value is not None
        ],
        "transcription": (ai.get("van_ban_nhan_dien") or "").strip(),
        "confidence": float(ai.get("diem_tin_cay") or 0.0),
        "syllables": syllables,
        **_feedback(syllables, heard_nothing),
        "parts": parts,
    }


class PronunciationScoringService:
    def __init__(self, ai_client: AIScoringClient | None = None, progress=learning_path_progress_service):
        self.ai_client = ai_client or AIScoringClient()
        self.progress = progress

    # ── Từ vựng học sinh được luyện ──────────────────────────────────────────
    @staticmethod
    def _open_vocabulary(db: Session, vocabulary_id: int) -> Vocabulary:
        """Chỉ từ đã duyệt thuộc bài đã duyệt + đang mở (cùng phạm vi với trang chủ đề)."""
        vocab = (
            db.query(Vocabulary)
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .filter(
                Vocabulary.id == vocabulary_id,
                Vocabulary.approval_status == "approved",
                Lesson.approval_status == "approved",
                Lesson.is_active.is_(True),
            )
            .first()
        )
        if vocab is None:
            raise PronunciationError("Không tìm thấy từ vựng hoặc từ chưa được mở.", 404)
        return vocab

    # ── Chấm điểm ────────────────────────────────────────────────────────────
    async def score_recording(
        self, db: Session, student: User, vocabulary_id: int, filename: str, content_type: str, data: bytes,
    ) -> dict:
        vocab = self._open_vocabulary(db, vocabulary_id)

        validate_recording(content_type, data)
        ai = await self.ai_client.score(vocab.word, filename, content_type, data)
        result = interpret_ai_result(ai)
        parts = result.pop("parts")

        detail = self._save_attempt(db, student, vocab, ai, result["overall"], parts)
        stats = self.word_stats(db, student, vocab.id)
        return {"practice_id": detail.id, "vocabulary_id": vocab.id, "word": vocab.word, **result, "stats": stats}

    def _save_attempt(self, db: Session, student: User, vocab: Vocabulary, ai: dict,
                      overall: int, parts: dict[str, int | None]) -> PracticeDetail:
        now = datetime.utcnow()
        session = self._current_session(db, student.id, now)
        detail = PracticeDetail(
            session_id=session.id,
            vocabulary_id=vocab.id,
            recording_url=None,  # không lưu giọng của trẻ
            ai_transcription=(ai.get("van_ban_nhan_dien") or "").strip() or None,
            initial_consonant_score=parts.get("initial"),
            final_consonant_score=parts.get("final"),
            tone_score=parts.get("tone"),
            overall_score=float(overall),
            created_at=now,
        )
        try:
            db.add(detail)
            db.flush()
            session.ended_at = now
            scores = [d.overall_score for d in session.practice_details if d.overall_score is not None]
            session.total_score = round(sum(scores) / len(scores), 2) if scores else None
            # Điểm vào chung: tiến độ bài học, lộ trình, tự lên cấp, thông báo
            self.progress.on_practice_saved(db, student.id, vocab.id)
            # Nhiều lượt điểm thấp liên tiếp → báo giảng viên phụ trách (tối đa 1 lần / ngày)
            expert_notify.check_student_needs_help(db, student, now)
            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(detail)
        return detail

    @staticmethod
    def _current_session(db: Session, student_id: int, now: datetime) -> PracticeSession:
        """Lượt luyện cách lượt trước ≤ practice_session_gap_minutes → cùng một buổi luyện."""
        latest = (
            db.query(PracticeSession)
            .filter(PracticeSession.user_id == student_id)
            .order_by(PracticeSession.started_at.desc(), PracticeSession.id.desc())
            .first()
        )
        gap = timedelta(minutes=settings.practice_session_gap_minutes)
        if latest is not None and now - (latest.ended_at or latest.started_at) <= gap:
            return latest
        session = PracticeSession(user_id=student_id, started_at=now, ended_at=now, total_score=None)
        db.add(session)
        db.flush()
        return session

    # ── Thống kê một từ của học sinh ─────────────────────────────────────────
    def word_stats(self, db: Session, student: User, vocabulary_id: int, history_limit: int = 10) -> dict:
        rows = (
            db.query(PracticeDetail.overall_score, PracticeDetail.created_at)
            .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
            .filter(
                PracticeSession.user_id == student.id,
                PracticeDetail.vocabulary_id == vocabulary_id,
                PracticeDetail.overall_score.isnot(None),
            )
            .order_by(PracticeDetail.created_at.desc(), PracticeDetail.id.desc())
            .all()
        )
        scores = [round(score, 1) for score, _ in rows]
        best = max(scores) if scores else None
        return {
            "attempts": len(rows),
            "best_score": best,
            "latest_score": scores[0] if scores else None,
            "completed": best is not None and best >= settings.word_completed_min_score,
            "history": [
                {"score": round(score, 1), "label": score_label(score), "practiced_at": created_at.isoformat()}
                for score, created_at in rows[:history_limit]
            ],
        }

    def stats_for(self, db: Session, student: User, vocabulary_id: int) -> dict:
        self._open_vocabulary(db, vocabulary_id)
        return self.word_stats(db, student, vocabulary_id)


pronunciation_scoring_service = PronunciationScoringService()
