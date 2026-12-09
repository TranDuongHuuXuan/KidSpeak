import logging
from math import ceil

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.user import User
from app.repository.lesson_repository import LessonRepository
from app.schemas.lesson_schema import LessonCategoryInput, LessonInput
from app.service.media_storage_service import (
    MediaStorageError,
    MediaValidationError,
    media_storage_service,
)
from app.service.ownership import (
    can_edit_category,
    can_manage_lesson,
    can_view_category,
    is_admin,
    new_category_owner,
    visible_categories_condition,
)

logger = logging.getLogger(__name__)


class LessonNotFoundError(Exception):
    pass


class LessonConflictError(Exception):
    pass


class LessonCategoryNotFoundError(Exception):
    pass


class LessonAccessDeniedError(Exception):
    pass


class LessonService:
    def __init__(self, repository=LessonRepository, media=media_storage_service):
        self.repository = repository
        self.media = media

    @staticmethod
    def pagination(skip: int, limit: int, total: int) -> dict:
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

    def _image_url(self, object_key: str | None) -> str | None:
        if not object_key:
            return None
        return self.media.get_file_url(object_key)

    def _category_data(self, category: LessonCategory, user: User | None = None) -> dict:
        return {
            "id": category.id,
            "name": category.name,
            "description": category.description,
            "image": self._image_url(category.image),
            "order": category.order or 0,
            "created_at": category.created_at,
            "updated_at": category.updated_at,
            "expert_id": category.expert_id,
            "owner_name": category.expert.full_name if category.expert else None,
            "is_shared": category.expert_id is None,
            "can_edit": can_edit_category(user, category) if user is not None else False,
        }

    # ── Quyền sở hữu (quy tắc chung: app/service/ownership.py) ──────────────
    def _visible_category(self, db: Session, category_id: int, user: User) -> LessonCategory:
        """Danh mục user được xem; danh mục riêng của Expert khác coi như không tồn tại."""
        category = self.repository.get_category(db, category_id)
        if not can_view_category(user, category):
            raise LessonNotFoundError("Không tìm thấy danh mục bài học.")
        return category

    def _editable_category(self, db: Session, category_id: int, user: User) -> LessonCategory:
        category = self._visible_category(db, category_id, user)
        if not can_edit_category(user, category):
            raise LessonAccessDeniedError("Bạn không có quyền chỉnh sửa hoặc xóa danh mục này.")
        return category

    def _selectable_category(self, db: Session, category_id: int, user: User) -> LessonCategory:
        """Danh mục được chọn khi tạo / sửa bài học: chỉ danh mục của chính mình (Admin: mọi danh mục)."""
        category = self.repository.get_category(db, category_id)
        if not can_view_category(user, category):
            raise LessonCategoryNotFoundError("Danh mục bài học không tồn tại.")
        return category

    def _owned_lesson(self, db: Session, lesson_id: int, user: User) -> Lesson:
        """Bài học user được quản lý; bài học của Expert khác coi như không tồn tại."""
        lesson = self.repository.get_lesson(db, lesson_id)
        if not can_manage_lesson(user, lesson):
            raise LessonNotFoundError("Không tìm thấy bài học.")
        return lesson

    def _lesson_data(self, lesson: Lesson) -> dict:
        return {
            "id": lesson.id,
            "category_id": lesson.category_id,
            "category_name": lesson.category.name if lesson.category else None,
            "created_by": lesson.creator_id,
            "creator_name": lesson.creator.full_name if lesson.creator else None,
            "creator_email": lesson.creator.email if lesson.creator else None,
            "title": lesson.title,
            "description": lesson.description,
            "level": lesson.level,
            "order": lesson.order or 0,
            "image": self._image_url(lesson.image),
            "is_published": lesson.is_published,
            "is_active": lesson.is_active,
            "approval_status": lesson.approval_status,
            "rejection_reason": lesson.rejection_reason,
            "approved_at": lesson.approved_at,
            "created_at": lesson.created_at,
            "updated_at": lesson.updated_at,
        }

    def vocab_image_url(self, vocab) -> str | None:
        """vocabularies.image_url lưu OBJECT KEY trên MinIO → đổi sang URL có chữ ký để trình duyệt tải được."""
        if not vocab.image_url:
            return None
        try:
            return self.media.get_file_url(vocab.image_url)
        except Exception:
            logger.exception("Could not generate image URL for vocab id=%s", vocab.id)
            return None

    def _vocab_data(self, vocab) -> dict:
        """Return a VocabularyResponse-compatible dict for a Vocabulary instance."""
        from app.service.tts_service import vocabulary_audio_fields
        from app.utils.vietnamese_syllable import analyze_word

        return {
            "id": vocab.id,
            "lesson_id": vocab.lesson_id,
            "word": vocab.word,
            "pronunciation": vocab.pronunciation,
            "image_url": self.vocab_image_url(vocab),
            **vocabulary_audio_fields(vocab, self.media),
            "order": vocab.order or 0,
            "approval_status": vocab.approval_status or "pending",
            "rejection_reason": vocab.rejection_reason,
            "created_at": vocab.created_at,
            "syllables": analyze_word(vocab.word),
        }

    @staticmethod
    def _safe_delete_image(media, object_key: str | None, allowed_prefix: str) -> None:
        if not object_key or not object_key.startswith(allowed_prefix):
            return
        try:
            media.delete_file(object_key)
        except Exception:
            logger.exception("Could not remove an unreferenced lesson image.")

    @staticmethod
    def _cleanup_uploaded_image(media, object_key: str | None) -> None:
        if not object_key:
            return
        try:
            media.delete_file(object_key)
        except Exception:
            logger.exception("Could not clean up an unreferenced uploaded lesson image.")

    async def _upload_image(self, image: UploadFile | None, folder: str) -> str | None:
        if image is None:
            return None
        uploaded = await self.media.upload_file(image, folder=folder, media_type="image")
        return uploaded["object_key"]

    def list_categories(self, db: Session, user: User, skip: int, limit: int):
        """Expert: chỉ danh mục của mình. Admin: tất cả."""
        categories, total = self.repository.list_categories(
            db, skip, limit, visible_categories_condition(user)
        )
        return [self._category_data(item, user) for item in categories], self.pagination(
            skip, limit, total
        )

    def get_category(self, db: Session, category_id: int, user: User) -> dict:
        return self._category_data(self._visible_category(db, category_id, user), user)

    async def create_category(
        self,
        db: Session,
        data: LessonCategoryInput,
        image: UploadFile | None,
        user: User,
    ) -> dict:
        name = data.name.strip()
        if not name:
            raise ValueError("Tên danh mục không được để trống.")
        owner_id = new_category_owner(user)  # luôn lấy từ tài khoản đăng nhập
        if self.repository.category_name_exists(db, name, owner_id=owner_id):
            raise LessonConflictError("Tên danh mục đã tồn tại.")

        object_key = await self._upload_image(image, "lesson-categories")
        category = LessonCategory(
            expert_id=owner_id,
            name=name,
            description=data.description.strip() if data.description else None,
            order=data.order,
            image=object_key,
        )
        try:
            category = self.repository.create_category(db, category)
        except IntegrityError as error:
            db.rollback()
            self._cleanup_uploaded_image(self.media, object_key)
            raise LessonConflictError("Tên danh mục đã tồn tại.") from error
        except Exception:
            db.rollback()
            self._cleanup_uploaded_image(self.media, object_key)
            raise
        return self._category_data(category, user)

    async def update_category(
        self,
        db: Session,
        category_id: int,
        data: LessonCategoryInput,
        image: UploadFile | None,
        user: User,
    ) -> dict:
        category = self._editable_category(db, category_id, user)
        name = data.name.strip()
        if not name:
            raise ValueError("Tên danh mục không được để trống.")
        # Chủ sở hữu không đổi khi cập nhật (kể cả khi Admin sửa danh mục của Expert)
        if self.repository.category_name_exists(
            db, name, owner_id=category.expert_id, exclude_id=category_id
        ):
            raise LessonConflictError("Tên danh mục đã tồn tại.")

        old_image = category.image
        new_image = await self._upload_image(image, f"lesson-categories/{category_id}")
        category.name = name
        category.description = data.description.strip() if data.description else None
        category.order = data.order
        if new_image:
            category.image = new_image
        try:
            category = self.repository.save_category(db, category)
        except IntegrityError as error:
            db.rollback()
            self._cleanup_uploaded_image(self.media, new_image)
            raise LessonConflictError("Tên danh mục đã tồn tại.") from error
        except Exception:
            db.rollback()
            self._cleanup_uploaded_image(self.media, new_image)
            raise
        if new_image and old_image != new_image:
            self._safe_delete_image(self.media, old_image, "lesson-categories/")
        return self._category_data(category, user)

    def delete_category(self, db: Session, category_id: int, user: User) -> None:
        category = self._editable_category(db, category_id, user)
        if self.repository.count_category_lessons(db, category_id):
            raise LessonConflictError(
                "Không thể xóa danh mục đang có bài học. Hãy chuyển hoặc xóa các bài học trước."
            )
        image = category.image
        self.repository.delete_category(db, category)
        self._safe_delete_image(self.media, image, "lesson-categories/")

    async def list_lessons(
        self,
        db: Session,
        *,
        skip: int,
        limit: int,
        category_id: int | None,
        level: str | None,
        is_published: bool | None,
        search: str | None,
        user: User,
        mine: bool = False,
    ):
        """Expert: luôn chỉ bài học của mình (bỏ qua tham số client).
        Admin: tất cả, hoặc chỉ bài của mình khi mine=True."""
        creator_id = user.id if (mine or not is_admin(user)) else None
        lessons, total = self.repository.list_lessons(
            db,
            skip=skip,
            limit=limit,
            category_id=category_id,
            level=level,
            is_published=is_published,
            search=search,
            creator_id=creator_id,
        )
        return [self._lesson_data(item) for item in lessons], self.pagination(
            skip, limit, total
        )

    def get_lesson(self, db: Session, lesson_id: int, user: User) -> dict:
        return self._lesson_data(self._owned_lesson(db, lesson_id, user))

    def get_lesson_detail(self, db: Session, lesson_id: int) -> dict:
        """Return full lesson data including vocabulary list."""
        lesson = self.repository.get_lesson_with_vocab(db, lesson_id)
        if not lesson:
            raise LessonNotFoundError("Không tìm thấy bài học.")
        data = self._lesson_data(lesson)
        data["vocabulary"] = [self._vocab_data(v) for v in lesson.vocabulary]
        return data

    def list_pending_approval(self, db: Session, skip: int, limit: int):
        lessons, total = self.repository.list_lessons_pending_approval(db, skip, limit)
        return [self._lesson_data(item) for item in lessons], self.pagination(
            skip, limit, total
        )

    async def create_lesson(
        self,
        db: Session,
        data: LessonInput,
        current_user: User,
        image: UploadFile | None,
    ) -> dict:
        self._selectable_category(db, data.category_id, current_user)
        title = data.title.strip()
        if not title:
            raise ValueError("Tên chủ đề không được để trống.")

        object_key = await self._upload_image(image, "lessons")
        lesson = Lesson(
            category_id=data.category_id,
            creator_id=current_user.id,
            title=title,
            description=data.description.strip() if data.description else None,
            level=data.level,
            order=data.order,
            image=object_key,
            is_published=data.is_published,
            approval_status="pending",
            is_active=False,
        )
        try:
            lesson = self.repository.create_lesson(db, lesson)
        except Exception:
            db.rollback()
            self._cleanup_uploaded_image(self.media, object_key)
            raise
        return self._lesson_data(lesson)

    async def update_lesson(
        self,
        db: Session,
        lesson_id: int,
        data: LessonInput,
        image: UploadFile | None,
        user: User,
    ) -> dict:
        # creator_id không bao giờ đổi khi cập nhật → không thể chiếm quyền sở hữu
        lesson = self._owned_lesson(db, lesson_id, user)
        self._selectable_category(db, data.category_id, user)
        title = data.title.strip()
        if not title:
            raise ValueError("Tên chủ đề không được để trống.")

        old_image = lesson.image
        new_image = await self._upload_image(image, f"lessons/{lesson_id}")
        lesson.category_id = data.category_id
        lesson.title = title
        lesson.description = data.description.strip() if data.description else None
        lesson.level = data.level
        lesson.order = data.order
        lesson.is_published = data.is_published
        if new_image:
            lesson.image = new_image
        try:
            lesson = self.repository.save_lesson(db, lesson)
        except Exception:
            db.rollback()
            self._cleanup_uploaded_image(self.media, new_image)
            raise
        if new_image and old_image != new_image:
            self._safe_delete_image(self.media, old_image, "lessons/")
        return self._lesson_data(lesson)

    def resubmit_lesson(self, db: Session, lesson_id: int, current_user) -> dict:
        """Expert gửi duyệt lại toàn bộ bài học bị từ chối: rejected → pending.

        Tái sử dụng trạng thái 'pending' có sẵn để bài học quay lại hàng đợi
        duyệt của Admin. Không thay đổi trạng thái duyệt của từ vựng.
        """
        lesson = self._owned_lesson(db, lesson_id, current_user)
        if lesson.approval_status != "rejected":
            raise LessonConflictError("Chỉ có thể gửi duyệt lại bài học đang bị từ chối.")
        lesson.approval_status = "pending"
        lesson.is_active = False
        lesson.approved_at = None
        lesson.approved_by = None
        # Giữ rejection_reason để Admin xem lý do lần trước; sẽ được xoá khi duyệt.
        try:
            lesson = self.repository.save_lesson(db, lesson)
        except Exception:
            db.rollback()
            raise
        return self._lesson_data(lesson)

    def delete_lesson(self, db: Session, lesson_id: int, user: User) -> None:
        lesson = self._owned_lesson(db, lesson_id, user)
        if self.repository.has_lesson_references(db, lesson_id):
            raise LessonConflictError(
                "Không thể xóa bài học đang có từ vựng, bình luận, đánh giá hoặc gợi ý luyện tập."
            )
        image = lesson.image
        self.repository.delete_lesson(db, lesson)
        self._safe_delete_image(self.media, image, "lessons/")

    async def list_active_lessons(
        self,
        db: Session,
        *,
        skip: int,
        limit: int,
        category_id,
        level,
        search,
    ):
        """Return only approved + active lessons for student-facing endpoints."""
        lessons, total = self.repository.list_lessons_for_student(
            db, skip, limit, category_id=category_id, level=level, search=search
        )
        return [self._lesson_data(item) for item in lessons], self.pagination(
            skip, limit, total
        )


lesson_service = LessonService()
