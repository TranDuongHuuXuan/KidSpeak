"""Admin lesson approval service."""
import logging
from datetime import datetime
from math import ceil

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.repository.lesson_repository import LessonRepository
from app.repository.vocabulary_repository import VocabularyRepository
from app.service.lesson_service import LessonConflictError, LessonNotFoundError, lesson_service
from app.service.tts_service import tts_service
from app.service.vocabulary_service import VocabularyNotFoundError

logger = logging.getLogger(__name__)


class AdminLessonService:
    def __init__(self, repo=LessonRepository, tts=tts_service, vocab_repo=VocabularyRepository):
        self.repo = repo
        self.tts = tts
        self.vocab_repo = vocab_repo

    @staticmethod
    def _pagination(skip: int, limit: int, total: int) -> dict:
        page = skip // limit + 1
        pages = ceil(total / limit) if total else 0
        return {
            "skip": skip,
            "limit": limit,
            "total": total,
            "current_page": page,
            "total_pages": pages,
            "has_next": page < pages,
            "has_prev": page > 1,
        }

    def list_pending(
        self,
        db: Session,
        skip: int,
        limit: int,
        status: str | None = "pending",
        email: str | None = None,
    ):
        lessons, total = self.repo.list_lessons_pending_approval(
            db, skip, limit, status=status, email=email
        )
        data = [lesson_service._lesson_data(lesson) for lesson in lessons]
        return data, self._pagination(skip, limit, total)

    def count_pending(self, db: Session) -> int:
        return self.repo.count_lessons_pending_approval(db)

    def get_detail(self, db: Session, lesson_id: int) -> dict:
        lesson = self.repo.get_lesson_with_vocab(db, lesson_id)
        if not lesson:
            raise LessonNotFoundError("Không tìm thấy bài học.")
        data = lesson_service._lesson_data(lesson)
        from app.service.vocabulary_service import vocabulary_service

        vocabulary = sorted(lesson.vocabulary, key=lambda item: (item.order or 0, item.id))
        data["vocabulary"] = [vocabulary_service._vocab_data(item) for item in vocabulary]
        return data

    async def approve(self, db: Session, lesson_id: int, admin_user: User) -> dict:
        lesson = self.repo.get_lesson(db, lesson_id)
        if not lesson:
            raise LessonNotFoundError("Không tìm thấy bài học.")
        lesson.approval_status = "approved"
        # is_active được cập nhật sau khi TTS hoàn thành — không set True ngay
        lesson.is_active = False
        lesson.rejection_reason = None
        lesson.approved_at = datetime.utcnow()
        lesson.approved_by = admin_user.id
        self.repo.save_lesson(db, lesson)
        # TTS chạy nền; lỗi chỉ log, không rollback trạng thái duyệt
        try:
            await self.tts.generate_for_lesson(db, lesson_id)
        except Exception:
            logger.exception("TTS generation failed for lesson_id=%s", lesson_id)
        return lesson_service._lesson_data(lesson)

    def approve_no_tts(self, db: Session, lesson_id: int, admin_user: User) -> dict:
        """Approve lesson ngay, TTS sẽ được gọi riêng qua BackgroundTask."""
        lesson = self.repo.get_lesson(db, lesson_id)
        if not lesson:
            raise LessonNotFoundError("Không tìm thấy bài học.")
        if lesson.approval_status != "pending":
            raise LessonConflictError(
                f"Bài học đang ở trạng thái '{lesson.approval_status}', không thể phê duyệt."
            )
        lesson.approval_status = "approved"
        lesson.is_active = False   # TTS chưa xong → chưa active
        lesson.rejection_reason = None
        lesson.approved_at = datetime.utcnow()
        lesson.approved_by = admin_user.id
        try:
            self.repo.save_lesson(db, lesson)  # commit duy nhất
        except Exception:
            db.rollback()
            raise
        # Sau commit: chỉ đọc dữ liệu đã refresh, không ghi thêm.
        return lesson_service._lesson_data(lesson)

    def reject(self, db: Session, lesson_id: int, reason: str, admin_user: User) -> dict:
        lesson = self.repo.get_lesson(db, lesson_id)
        if not lesson:
            raise LessonNotFoundError("Không tìm thấy bài học.")
        lesson.approval_status = "rejected"
        lesson.is_active = False
        lesson.rejection_reason = reason.strip()
        self.repo.save_lesson(db, lesson)
        return lesson_service._lesson_data(lesson)

    # ── Vocabulary approval ───────────────────────────────────────────────────

    def _get_vocab(self, db: Session, lesson_id: int, vocab_id: int) -> Vocabulary:
        """Return vocabulary and verify it belongs to the lesson."""
        vocab = self.vocab_repo.get(db, vocab_id)
        if not vocab or vocab.lesson_id != lesson_id:
            raise VocabularyNotFoundError("Không tìm thấy từ vựng.")
        return vocab

    def approve_vocabulary(
        self, db: Session, lesson_id: int, vocab_id: int
    ) -> dict:
        """Admin approves a single vocabulary word."""
        vocab = self._get_vocab(db, lesson_id, vocab_id)
        vocab.approval_status = "approved"
        vocab.rejection_reason = None
        self.vocab_repo.save(db, vocab)
        from app.service.vocabulary_service import vocabulary_service
        return vocabulary_service._vocab_data(vocab)

    def reject_vocabulary(
        self, db: Session, lesson_id: int, vocab_id: int, reason: str
    ) -> dict:
        """Admin rejects a single vocabulary word with a reason."""
        vocab = self._get_vocab(db, lesson_id, vocab_id)
        vocab.approval_status = "rejected"
        vocab.rejection_reason = reason.strip()
        self.vocab_repo.save(db, vocab)
        from app.service.vocabulary_service import vocabulary_service
        return vocabulary_service._vocab_data(vocab)


admin_lesson_service = AdminLessonService()
