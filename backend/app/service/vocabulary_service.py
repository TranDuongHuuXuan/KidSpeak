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
from app.service.ownership import can_manage_lesson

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

        from app.service.tts_service import vocabulary_audio_fields
        from app.utils.vietnamese_syllable import analyze_word

        return {
            "id": vocab.id,
            "lesson_id": vocab.lesson_id,
            "word": vocab.word,
            "pronunciation": vocab.pronunciation,
            "image_url": image_url,
            **vocabulary_audio_fields(vocab, self.media),
            "order": vocab.order or 0,
            "approval_status": vocab.approval_status or "pending",
            "rejection_reason": vocab.rejection_reason,
            "created_at": vocab.created_at,
            "syllables": analyze_word(vocab.word),
        }

    # ── Permission helpers ───────────────────────────────────────────────────

    def _get_lesson_owned_by(self, db: Session, lesson_id: int, user: User):
        """Bài học cha mà user được quản lý (quy tắc chung: app/service/ownership.py).

        Bài học của Expert khác coi như không tồn tại (404), giống API bài học,
        để không lộ dữ liệu của Expert khác.
        """
        lesson = self.lesson_repo.get_lesson(db, lesson_id)
        if not can_manage_lesson(user, lesson):
            raise VocabularyLessonNotFoundError("Không tìm thấy bài học.")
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
        old_audio_keys: list[str] = []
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
            from app.service.tts_service import reset_vocabulary_audio

            old_audio_keys = reset_vocabulary_audio(vocab)

        try:
            vocab = self.repo.save(db, vocab)
        except Exception:
            db.rollback()
            self._safe_delete(self.media, new_image_key)
            raise

        if old_image_key and old_image_key != vocab.image_url:
            self._safe_delete(self.media, old_image_key)
        for old_audio_key in old_audio_keys:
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
        audio_keys = {
            vocab.audio_object_key,
            vocab.spelling_audio_object_key,
            vocab.normal_audio_object_key,
        } - {None}
        self.repo.delete(db, vocab)
        self._safe_delete(self.media, image_key)
        for audio_key in audio_keys:
            self._safe_delete(self.media, audio_key)

    async def retry_audio(
        self,
        db: Session,
        lesson_id: int,
        vocab_id: int,
        current_user: User,
        audio_type: str | None = None,
    ) -> dict:
        """Expert tạo lại audio chưa ready; audio_type = spelling | normal để retry riêng."""
        self._get_lesson_owned_by(db, lesson_id, current_user)
        vocab = self._get_vocab_in_lesson(db, lesson_id, vocab_id)
        from app.service.tts_service import AUDIO_TYPES, tts_service
        if audio_type is not None and audio_type not in AUDIO_TYPES:
            raise ValueError("Loại audio phải là 'spelling' hoặc 'normal'.")
        await tts_service._generate_one(db, vocab, [audio_type] if audio_type else None)
        await tts_service.spelling_clips.ensure_for_words(db, [vocab.word])
        vocab = self.repo.get(db, vocab_id)
        return self._vocab_data(vocab)


vocabulary_service = VocabularyService()
