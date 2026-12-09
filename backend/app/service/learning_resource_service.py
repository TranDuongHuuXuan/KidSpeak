"""Kho học liệu của Expert: tạo (upload MinIO), liệt kê, đính kèm vào chủ đề / từ vựng và gửi duyệt."""
import logging
import math
from datetime import datetime
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.learning_resource import LearningResource
from app.models.resource_usage import (
    TARGET_CATEGORY,
    TARGET_LESSON,
    TARGET_VOCABULARY,
    USAGE_APPROVED,
    USAGE_PENDING,
    USAGE_REJECTED,
    ResourceUsage,
)
from app.repository.learning_resource_repository import (
    REVIEW_TYPES,
    STATUS_UNUSED,
    LearningResourceRepository,
    learning_resource_repository,
)
from app.schemas.learning_resource_schema import (
    AttachVocabularyOption,
    LearningResourceItem,
    LearningResourceTypeCount,
    ResourceUsageItem,
)
from app.service.learning_resource_file import (
    RESOURCE_TYPES,
    ResourceFileError,
    max_bytes_for,
    validate_resource_file,
)
from app.service.media_storage_service import MediaStorageError, media_storage_service

logger = logging.getLogger(__name__)

_TARGET_NOT_FOUND = {
    TARGET_CATEGORY: "Không tìm thấy chủ đề.",
    TARGET_LESSON: "Không tìm thấy bài học.",
    TARGET_VOCABULARY: "Không tìm thấy từ vựng.",
}


class LearningResourceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def pagination_info(skip: int, limit: int, total: int) -> dict:
    return {
        "skip": skip,
        "limit": limit,
        "total": total,
        "current_page": skip // limit + 1,
        "total_pages": max(1, math.ceil(total / limit)),
        "has_next": skip + limit < total,
        "has_prev": skip > 0,
    }


def describe_usages(db: Session, usages: list[ResourceUsage], repository=learning_resource_repository) -> dict[int, ResourceUsageItem]:
    """usage.id → ResourceUsageItem có tên chủ đề / bài học / từ vựng (tra cứu theo lô)."""
    by_type: dict[str, set[int]] = {}
    for usage in usages:
        by_type.setdefault(usage.target_type, set()).add(usage.target_id)
    categories = repository.category_targets(db, by_type.get(TARGET_CATEGORY, set()))
    lessons = repository.lesson_targets(db, by_type.get(TARGET_LESSON, set()))
    vocabularies = repository.vocabulary_targets(db, by_type.get("VOCABULARY", set()))

    result = {}
    for usage in usages:
        names = {}
        if usage.target_type == TARGET_CATEGORY:
            name = categories.get(usage.target_id)
            names = {"target_name": name, "category_id": usage.target_id if name else None, "category_name": name}
        elif usage.target_type == TARGET_LESSON:
            title, category_id, category_name = lessons.get(usage.target_id, (None, None, None))
            names = {
                "target_name": title, "lesson_id": usage.target_id if title else None, "lesson_title": title,
                "category_id": category_id, "category_name": category_name,
            }
        else:
            word, lesson_id, lesson_title, category_id, category_name = vocabularies.get(
                usage.target_id, (None, None, None, None, None)
            )
            names = {
                "target_name": word, "lesson_id": lesson_id, "lesson_title": lesson_title,
                "category_id": category_id, "category_name": category_name,
            }
        result[usage.id] = ResourceUsageItem(
            id=usage.id,
            target_type=usage.target_type,
            target_id=usage.target_id,
            status=usage.status,
            reject_reason=usage.reject_reason,
            submitted_at=usage.submitted_at,
            reviewed_at=usage.reviewed_at,
            **names,
        )
    return result


def sync_resource_reject(db: Session, resource: LearningResource, repository=learning_resource_repository) -> None:
    """learning_resources.reject_status / reject_reason phản ánh lần gửi duyệt gần nhất."""
    db.flush()
    latest = repository.latest_usage(db, resource.id)
    rejected = latest is not None and latest.status == USAGE_REJECTED
    resource.reject_status = rejected
    resource.reject_reason = latest.reject_reason if rejected else None


class LearningResourceService:
    def __init__(self, storage=media_storage_service, repository: LearningResourceRepository = learning_resource_repository):
        self.storage = storage
        self.repository = repository

    # ── Tạo học liệu ─────────────────────────────────────────────────────────
    async def create(self, db: Session, expert_id: int, name: str, resource_type: str, file: UploadFile) -> LearningResourceItem:
        clean_name = (name or "").strip()
        if not 1 <= len(clean_name) <= 255:
            raise LearningResourceError("Tên học liệu phải từ 1 đến 255 ký tự.")
        resource_type = (resource_type or "").strip().upper()
        if resource_type not in RESOURCE_TYPES:
            raise LearningResourceError("Loại học liệu không hợp lệ.")

        try:
            data = await file.read(max_bytes_for(resource_type) + 1)
        except Exception as error:
            raise LearningResourceError("Không thể đọc nội dung file tải lên.") from error
        try:
            validated = validate_resource_file(resource_type, file.filename, data)
        except ResourceFileError as error:
            raise LearningResourceError(error.message, error.status_code) from error

        # object_key do server sinh, không dùng tên file của client
        object_key = f"learning-resources/{expert_id}/{resource_type.lower()}/{uuid4().hex}{validated.extension}"
        try:
            self.storage.put_bytes(object_key, validated.data, validated.mime_type, {"expert-id": str(expert_id)})
        except MediaStorageError as error:
            raise LearningResourceError("Không thể lưu file lúc này. Vui lòng thử lại sau.", 502) from error

        resource = LearningResource(
            expert_id=expert_id,
            name=clean_name,
            resource_type=resource_type,
            object_key=object_key,
            mime_type=validated.mime_type,
            file_size=len(validated.data),
        )
        try:
            self.repository.add(db, resource)
            db.commit()
            db.refresh(resource)
        except SQLAlchemyError as error:
            db.rollback()
            self._delete_quietly(object_key)
            logger.error("Database error while creating a learning resource.")
            raise LearningResourceError("Không thể lưu học liệu lúc này.", 500) from error
        return self.to_items(db, [resource])[0]

    # ── Cập nhật tên / thay file ─────────────────────────────────────────────
    async def update(
        self, db: Session, expert_id: int, resource_id: int, name: str | None, file: UploadFile | None,
    ) -> LearningResourceItem:
        resource = self.repository.get_owned(db, resource_id, expert_id)
        if resource is None:
            raise LearningResourceError("Không tìm thấy học liệu.", 404)
        usages = self.repository.usages_for(db, [resource.id])
        self._ensure_not_approved(usages)
        if any(usage.status == USAGE_PENDING for usage in usages):
            raise LearningResourceError("Học liệu đang chờ duyệt, chưa thể cập nhật.", 409)

        clean_name = None
        if name is not None:
            clean_name = name.strip()
            if not 1 <= len(clean_name) <= 255:
                raise LearningResourceError("Tên học liệu phải từ 1 đến 255 ký tự.")
        if clean_name is None and file is None:
            raise LearningResourceError("Không có thay đổi nào để cập nhật.")

        new_key = None
        validated = None
        if file is not None:
            try:
                data = await file.read(max_bytes_for(resource.resource_type) + 1)
            except Exception as error:
                raise LearningResourceError("Không thể đọc nội dung file tải lên.") from error
            try:
                validated = validate_resource_file(resource.resource_type, file.filename, data)
            except ResourceFileError as error:
                raise LearningResourceError(error.message, error.status_code) from error
            # Object mới với key mới → URL mới, trình duyệt không hiển thị ảnh cũ từ cache
            new_key = (
                f"learning-resources/{expert_id}/{resource.resource_type.lower()}/{uuid4().hex}{validated.extension}"
            )
            try:
                self.storage.put_bytes(new_key, validated.data, validated.mime_type, {"expert-id": str(expert_id)})
            except MediaStorageError as error:
                raise LearningResourceError("Không thể lưu file lúc này. Vui lòng thử lại sau.", 502) from error

        old_key = resource.object_key
        try:
            if clean_name is not None:
                resource.name = clean_name
            if validated is not None:
                resource.object_key = new_key
                resource.mime_type = validated.mime_type
                resource.file_size = len(validated.data)
            db.commit()
            db.refresh(resource)
        except SQLAlchemyError as error:
            db.rollback()
            if new_key:
                self._delete_quietly(new_key)
            logger.error("Database error while updating a learning resource.")
            raise LearningResourceError("Không thể cập nhật học liệu lúc này.", 500) from error

        if new_key and old_key != new_key:
            self._delete_quietly(old_key)
        return self.to_items(db, [resource])[0]

    # ── Xóa học liệu ─────────────────────────────────────────────────────────
    def delete(self, db: Session, expert_id: int, resource_id: int) -> None:
        """Xóa học liệu (kèm mọi lần đính kèm) và file trên MinIO.

        Không xóa khi đang có yêu cầu chờ duyệt (Admin có thể đang xem)."""
        resource = self.repository.get_owned(db, resource_id, expert_id)
        if resource is None:
            raise LearningResourceError("Không tìm thấy học liệu.", 404)
        usages = self.repository.usages_for(db, [resource.id])
        if any(usage.status == USAGE_PENDING for usage in usages):
            raise LearningResourceError("Học liệu đang chờ duyệt, chưa thể xóa.", 409)
        object_key = resource.object_key
        try:
            db.delete(resource)  # resource_usages bị xóa theo (cascade)
            db.commit()
        except SQLAlchemyError as error:
            db.rollback()
            logger.error("Database error while deleting a learning resource.")
            raise LearningResourceError("Không thể xóa học liệu lúc này.", 500) from error
        self._delete_quietly(object_key)  # chỉ xóa file sau khi DB đã xóa thành công

    # ── Danh sách ────────────────────────────────────────────────────────────
    def list(self, db: Session, expert_id: int, *, resource_type, status, category_id, lesson_id, search, skip, limit):
        rows, total = self.repository.list_for_expert(
            db,
            expert_id,
            resource_type=resource_type,
            status=status,
            category_id=category_id,
            lesson_id=lesson_id,
            search=(search or "").strip() or None,
            skip=skip,
            limit=limit,
        )
        return self.to_items(db, rows), pagination_info(skip, limit, total)

    def summary(self, db: Session, expert_id: int) -> list[LearningResourceTypeCount]:
        counts = self.repository.count_by_type(db, expert_id)
        return [LearningResourceTypeCount(resource_type=t, count=counts.get(t, 0)) for t in RESOURCE_TYPES]

    # ── Đính kèm vào chủ đề / từ vựng (tạo yêu cầu duyệt) ────────────────────
    def vocabulary_options(
        self, db: Session, user, category_id: int, search: str | None, lesson_id: int | None = None,
    ) -> list[AttachVocabularyOption]:
        if not self.repository.target_accessible(db, TARGET_CATEGORY, category_id, user):
            raise LearningResourceError("Không tìm thấy chủ đề.", 404)
        rows = self.repository.vocabularies_in_category(
            db, category_id, user, (search or "").strip() or None, lesson_id=lesson_id,
        )
        return [
            AttachVocabularyOption(id=vid, word=word, pronunciation=pron, lesson_id=lid, lesson_title=title)
            for vid, word, pron, lid, title in rows
        ]

    def attach(self, db: Session, user, resource_id: int, target_type: str, target_id: int) -> LearningResourceItem:
        resource = self.repository.get_owned(db, resource_id, user.id)
        if resource is None:
            raise LearningResourceError("Không tìm thấy học liệu.", 404)
        # Hình ảnh / âm thanh / video cần Admin duyệt; tài liệu, bảng tính, tệp nén được duyệt ngay
        needs_review = resource.resource_type in REVIEW_TYPES
        self._ensure_not_approved(self.repository.usages_for(db, [resource.id]))
        # Chỉ chủ đề của mình, bài học của mình và từ vựng trong bài học của mình
        if not self.repository.target_accessible(db, target_type, target_id, user):
            raise LearningResourceError(_TARGET_NOT_FOUND.get(target_type, "Không tìm thấy đối tượng đính kèm."), 404)

        usage = self.repository.find_usage(db, resource.id, target_type, target_id)
        if usage is not None and usage.status == USAGE_PENDING:
            raise LearningResourceError("Học liệu đã được gửi đính kèm vào đây và đang chờ duyệt.", 409)
        if usage is not None and usage.status == USAGE_APPROVED:
            raise LearningResourceError("Học liệu đã được đính kèm vào đây.", 409)
        try:
            if usage is None:
                usage = self.repository.add(db, ResourceUsage(
                    resource_id=resource.id, target_type=target_type, target_id=target_id,
                ))
            self._mark_pending(usage)  # mới, hoặc bị từ chối trước đó → gửi duyệt lại
            if not needs_review:
                usage.status = USAGE_APPROVED
                usage.reviewed_at = usage.submitted_at  # tự động, không có người duyệt
            sync_resource_reject(db, resource, self.repository)
            db.commit()
        except IntegrityError as error:  # hai yêu cầu cùng lúc vào cùng một đích
            db.rollback()
            raise LearningResourceError("Học liệu đã được gửi đính kèm vào đây.", 409) from error
        db.refresh(resource)
        return self.to_items(db, [resource])[0]

    def resubmit(self, db: Session, expert_id: int, usage_id: int) -> LearningResourceItem:
        usage = self.repository.get_usage_owned(db, usage_id, expert_id)
        if usage is None:
            raise LearningResourceError("Không tìm thấy yêu cầu đính kèm.", 404)
        if usage.status != USAGE_REJECTED:
            raise LearningResourceError("Chỉ gửi duyệt lại được yêu cầu đã bị từ chối.", 409)
        self._ensure_not_approved(self.repository.usages_for(db, [usage.resource_id]))
        self._mark_pending(usage)
        resource = usage.resource
        sync_resource_reject(db, resource, self.repository)
        db.commit()
        db.refresh(resource)
        return self.to_items(db, [resource])[0]

    # ── Helpers ──────────────────────────────────────────────────────────────
    @staticmethod
    def _ensure_not_approved(usages: list[ResourceUsage]) -> None:
        """Đã được duyệt đính kèm → học liệu bị khóa: không đính kèm thêm, không cập nhật, chỉ xóa."""
        if any(usage.status == USAGE_APPROVED for usage in usages):
            raise LearningResourceError("Học liệu đã được duyệt đính kèm, chỉ có thể xóa.", 409)

    @staticmethod
    def _mark_pending(usage: ResourceUsage) -> None:
        usage.status = USAGE_PENDING
        usage.submitted_at = datetime.utcnow()
        usage.reject_reason = None
        usage.reviewed_by = None
        usage.reviewed_at = None

    def to_items(self, db: Session, resources: list[LearningResource]) -> list[LearningResourceItem]:
        usages = self.repository.usages_for(db, [r.id for r in resources])
        described = describe_usages(db, usages, self.repository)
        usage_map: dict[int, list[ResourceUsageItem]] = {}
        for usage in usages:  # đã sắp mới gửi trước
            usage_map.setdefault(usage.resource_id, []).append(described[usage.id])

        items = []
        for resource in resources:
            resource_usages = usage_map.get(resource.id, [])
            latest = resource_usages[0] if resource_usages else None
            items.append(LearningResourceItem(
                id=resource.id,
                name=resource.name,
                resource_type=resource.resource_type,
                mime_type=resource.mime_type,
                file_size=resource.file_size,
                created_at=resource.created_at,
                status=latest.status if latest else STATUS_UNUSED,
                reject_status=resource.reject_status,
                reject_reason=latest.reject_reason if latest and latest.status == USAGE_REJECTED else resource.reject_reason,
                url=self.sign(resource.object_key),
                usages=resource_usages,
            ))
        return items

    def sign(self, object_key: str) -> str | None:
        try:
            return self.storage.sign_url(object_key)
        except Exception:
            logger.warning("Could not sign a learning resource URL.")
            return None

    def _delete_quietly(self, object_key: str) -> None:
        try:
            self.storage.delete_file(object_key)
        except Exception:
            logger.exception("Could not clean up an unreferenced learning resource object.")


learning_resource_service = LearningResourceService()
