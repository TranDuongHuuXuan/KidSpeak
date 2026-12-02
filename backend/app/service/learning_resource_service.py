"""Kho học liệu của Expert: tạo (upload MinIO) và liệt kê theo loại / trạng thái / chủ đề / bài học."""
import logging
import math
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.learning_resource import LearningResource
from app.models.resource_usage import TARGET_LESSON
from app.repository.learning_resource_repository import (
    STATUS_IN_USE,
    STATUS_REJECTED,
    STATUS_UNUSED,
    LearningResourceRepository,
    learning_resource_repository,
)
from app.schemas.learning_resource_schema import (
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


class LearningResourceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _pagination(skip: int, limit: int, total: int) -> dict:
    return {
        "skip": skip,
        "limit": limit,
        "total": total,
        "current_page": skip // limit + 1,
        "total_pages": max(1, math.ceil(total / limit)),
        "has_next": skip + limit < total,
        "has_prev": skip > 0,
    }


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
        return self._to_items(db, [resource])[0]

    # ── Danh sách ────────────────────────────────────────────────────────────
    def list(
        self,
        db: Session,
        expert_id: int,
        *,
        resource_type: str | None,
        status: str | None,
        category_id: int | None,
        lesson_id: int | None,
        search: str | None,
        skip: int,
        limit: int,
    ) -> tuple[list[LearningResourceItem], dict]:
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
        return self._to_items(db, rows), _pagination(skip, limit, total)

    def summary(self, db: Session, expert_id: int) -> list[LearningResourceTypeCount]:
        counts = self.repository.count_by_type(db, expert_id)
        return [LearningResourceTypeCount(resource_type=t, count=counts.get(t, 0)) for t in RESOURCE_TYPES]

    # ── Helpers ──────────────────────────────────────────────────────────────
    def _to_items(self, db: Session, resources: list[LearningResource]) -> list[LearningResourceItem]:
        usages = self.repository.usages_for(db, [r.id for r in resources])
        lesson_ids = {u.target_id for u in usages if u.target_type == TARGET_LESSON}
        vocab_ids = {u.target_id for u in usages if u.target_type != TARGET_LESSON}
        lessons = self.repository.lesson_targets(db, lesson_ids)
        vocabularies = self.repository.vocabulary_targets(db, vocab_ids)

        usage_map: dict[int, list[ResourceUsageItem]] = {}
        for usage in usages:
            if usage.target_type == TARGET_LESSON:
                title, category_id, category_name = lessons.get(usage.target_id, (None, None, None))
                item = ResourceUsageItem(
                    target_type=usage.target_type, target_id=usage.target_id, target_name=title,
                    lesson_id=usage.target_id, lesson_title=title,
                    category_id=category_id, category_name=category_name,
                )
            else:
                word, lesson_id, lesson_title, category_id, category_name = vocabularies.get(
                    usage.target_id, (None, None, None, None, None)
                )
                item = ResourceUsageItem(
                    target_type=usage.target_type, target_id=usage.target_id, target_name=word,
                    lesson_id=lesson_id, lesson_title=lesson_title,
                    category_id=category_id, category_name=category_name,
                )
            usage_map.setdefault(usage.resource_id, []).append(item)

        items = []
        for resource in resources:
            resource_usages = usage_map.get(resource.id, [])
            if resource.reject_status:
                status = STATUS_REJECTED
            elif resource_usages:
                status = STATUS_IN_USE
            else:
                status = STATUS_UNUSED
            items.append(LearningResourceItem(
                id=resource.id,
                name=resource.name,
                resource_type=resource.resource_type,
                mime_type=resource.mime_type,
                file_size=resource.file_size,
                created_at=resource.created_at,
                status=status,
                reject_status=resource.reject_status,
                reject_reason=resource.reject_reason,
                url=self._sign(resource.object_key),
                usages=resource_usages,
            ))
        return items

    def _sign(self, object_key: str) -> str | None:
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
