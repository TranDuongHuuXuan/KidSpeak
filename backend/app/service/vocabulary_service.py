"""Expert vocabulary management service."""
import logging
from math import ceil

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.repository.lesson_repository import LessonRepository
from app.repository.vocabulary_repository import VocabularyRepository
from app.service.media_storage_service import (
    MediaStorageError,
    MediaValidationError,
    media_storage_service,
)

logger = logging.getLogger(__name__)


class VocabularyNotFoundError(Exception):
    pass


class VocabularyForbiddenError(Exception):
    pass


class VocabularyLessonNotFoundError(Exception):
    pass


class VocabularyDuplicateError(Exception):
    pass


class VocabularyService:
    def __init__(
        self,
        repo: type[VocabularyRepository] = VocabularyRepository,
        lesson_repo: type[LessonRepository] = LessonRepository,
        media=media_storage_service,
    ):
        self.repo = repo
        self.lesson_repo = lesson_repo
        self.media = media

    # ── Pagination helper ────────────────────────────────────────────────────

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

    # ── Data serialiser ──────────────────────────────────────────────────────

    def _vocab_data(self, vocab: Vocabulary) -> dict:
        image_url = None
        if vocab.image_url:
            try:
                image_url = self.media.get_file_url(vocab.image_url)
            except Exception:
                logger.exception("Could not generate image URL for vocab id=%s", vocab.id)

        audio_url = None
        if vocab.audio_status == "ready" and vocab.audio_object_key:
            try:
                audio_url = self.media.get_file_url(vocab.audio_object_key)
            except Exception:
                logger.exception("Could not generate audio URL for vocab id=%s", vocab.id)

        return {
            "id": vocab.id,
            "lesson_id": vocab.lesson_id,
            "word": vocab.word,
            "pronunciation": vocab.pronunciation,
            "image_url": image_url,
            "audio_status": vocab.audio_status,
            "audio_url": audio_url,
            "audio_error": vocab.audio_error,
            "audio_generated_at": vocab.audio_generated_at,
            "tts_provider": getattr(vocab, "tts_provider", None),
            "order": vocab.order or 0,
            "approval_status": vocab.approval_status or "pending",
            "rejection_reason": vocab.rejection_reason,
            "created_at": vocab.created_at,
        }

    # ── Permission helpers ───────────────────────────────────────────────────

    def _get_lesson_owned_by(self, db: Session, lesson_id: int, user: User):
        """Return the lesson if it exists and belongs to the given user; raise otherwise."""
        lesson = self.lesson_repo.get_lesson(db, lesson_id)
        if not lesson:
            raise VocabularyLessonNotFoundError("Không tìm thấy bài học.")
        role_name = user.role.name.upper() if user.role else ""
        if role_name != "ADMIN" and lesson.creator_id != user.id:
            raise VocabularyForbiddenError("Bạn không có quyền quản lý từ vựng của bài học này.")
        return lesson

    def _get_vocab_in_lesson(self, db: Session, lesson_id: int, vocab_id: int) -> Vocabulary:
        vocab = self.repo.get(db, vocab_id)
        if not vocab or vocab.lesson_id != lesson_id:
            raise VocabularyNotFoundError("Không tìm thấy từ vựng.")
        return vocab

    # ── Validation ───────────────────────────────────────────────────────────

    def _validate_word(
        self, db: Session, lesson_id: int, word: str, exclude_id: int | None = None
    ) -> str:
        word = (word or "").strip()
        if not word:
            raise ValueError("Tên từ vựng không được để trống.")
        if len(word) > 200:
            raise ValueError("Từ vựng không được vượt quá 200 ký tự.")
        if self.repo.word_exists(db, lesson_id, word, exclude_id=exclude_id):
            raise VocabularyDuplicateError(f"Từ vựng \"{word}\" đã tồn tại trong bài học này.")
        return word

    # ── Media helpers ────────────────────────────────────────────────────────

    async def _upload_image(self, image: UploadFile, folder: str) -> str:
        result = await self.media.upload_file(image, folder=folder, media_type="image")
        return result["object_key"]

    @staticmethod
    def _safe_delete(media, object_key: str | None) -> None:
        if not object_key:
            return
        try:
            media.delete_file(object_key)
        except Exception:
            logger.exception("Could not delete media object_key=%s", object_key)

    # ── Public API ───────────────────────────────────────────────────────────

    def list_vocabularies(
        self,
        db: Session,
        lesson_id: int,
        current_user: User,
        *,
        skip: int,
        limit: int,
        search: str | None,
        audio_status: str | None,
        approval_status: str | None,
    ):
        self._get_lesson_owned_by(db, lesson_id, current_user)
        items, total = self.repo.list_by_lesson(
            db,
            lesson_id,
            skip=skip,
            limit=limit,
            search=search,
            audio_status=audio_status,
            approval_status=approval_status,
        )
        return [self._vocab_data(v) for v in items], self._pagination(skip, limit, total)

    async def create_vocabulary(
        self,
        db: Session,
        lesson_id: int,
        current_user: User,
        *,
        word: str,
        pronunciation: str | None,
        order: int,
        image: UploadFile | None,
    ) -> dict:
        self._get_lesson_owned_by(db, lesson_id, current_user)
        word = self._validate_word(db, lesson_id, word)

        image_key: str | None = None
        if image:
            image_key = await self._upload_image(image, f"vocabulary-images/{lesson_id}")

        # Audio để ở trạng thái "pending" — sẽ được tạo bởi TTS khi Admin duyệt bài học.
        vocab = Vocabulary(
            lesson_id=lesson_id,
            word=word,
            pronunciation=pronunciation.strip() if pronunciation and pronunciation.strip() else None,
            image_url=image_key,
            order=order,
            audio_status="pending",
            approval_status="pending",
        )
        try:
            vocab = self.repo.create(db, vocab)
        except Exception:
            db.rollback()
            self._safe_delete(self.media, image_key)
            raise
        return self._vocab_data(vocab)

    def get_vocabulary(
        self,
        db: Session,
        lesson_id: int,
        vocab_id: int,
        current_user: User,
    ) -> dict:
        self._get_lesson_owned_by(db, lesson_id, current_user)
        return self._vocab_data(self._get_vocab_in_lesson(db, lesson_id, vocab_id))

    async def update_vocabulary(
        self,
        db: Session,
        lesson_id: int,
        vocab_id: int,
        current_user: User,
        *,
        word: str,
        pronunciation: str | None,
        order: int,
        image: UploadFile | None,
        remove_image: bool = False,
    ) -> dict:
        self._get_lesson_owned_by(db, lesson_id, current_user)
        vocab = self._get_vocab_in_lesson(db, lesson_id, vocab_id)
        word = self._validate_word(db, lesson_id, word, exclude_id=vocab_id)

        old_image_key = vocab.image_url
        old_audio_key = vocab.audio_object_key
        new_image_key: str | None = None
        if image:
            new_image_key = await self._upload_image(image, f"vocabulary-images/{lesson_id}")

        word_changed = word != vocab.word
        vocab.word = word
        vocab.pronunciation = pronunciation.strip() if pronunciation and pronunciation.strip() else None
        vocab.order = order
        if new_image_key:
            vocab.image_url = new_image_key
        elif remove_image:
            vocab.image_url = None

        # Nội dung thay đổi → phải duyệt lại.
        vocab.approval_status = "pending"
        vocab.rejection_reason = None

        # Đổi chữ → audio cũ không còn đúng, đưa về "pending" để TTS tạo lại sau.
        if word_changed:
            vocab.audio_status = "pending"
            vocab.audio_object_key = None
            vocab.audio_error = None
            vocab.audio_generated_at = None
            vocab.tts_provider = None

        try:
            vocab = self.repo.save(db, vocab)
        except Exception:
            db.rollback()
            self._safe_delete(self.media, new_image_key)
            raise

        if old_image_key and old_image_key != vocab.image_url:
            self._safe_delete(self.media, old_image_key)
        if word_changed and old_audio_key:
            self._safe_delete(self.media, old_audio_key)

        return self._vocab_data(vocab)

    def delete_vocabulary(
        self,
        db: Session,
        lesson_id: int,
        vocab_id: int,
        current_user: User,
    ) -> None:
        self._get_lesson_owned_by(db, lesson_id, current_user)
        vocab = self._get_vocab_in_lesson(db, lesson_id, vocab_id)

        image_key = vocab.image_url
        audio_key = vocab.audio_object_key
        self.repo.delete(db, vocab)
        self._safe_delete(self.media, image_key)
        self._safe_delete(self.media, audio_key)

    async def retry_audio(
        self,
        db: Session,
        lesson_id: int,
        vocab_id: int,
        current_user: User,
    ) -> dict:
        self._get_lesson_owned_by(db, lesson_id, current_user)
        vocab = self._get_vocab_in_lesson(db, lesson_id, vocab_id)
        from app.service.tts_service import tts_service
        await tts_service._generate_one(db, vocab)
        vocab = self.repo.get(db, vocab_id)
        return self._vocab_data(vocab)


vocabulary_service = VocabularyService()
