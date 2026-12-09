"""Tài liệu đính kèm cho học sinh trong trang luyện tập.

Giảng viên đính học liệu (audio, video, tài liệu, ảnh, ...) vào chủ đề (CATEGORY), bài học (LESSON)
hoặc từng từ vựng (VOCABULARY). Học sinh chỉ thấy học liệu:
- của bài đang mở (đã duyệt & đang hoạt động) — gồm học liệu của chủ đề chứa bài, của bài và của
  các từ vựng đã duyệt trong bài;
- có lần đính kèm đã được Admin DUYỆT (APPROVED) và học liệu không bị từ chối.

File nằm ở MinIO (private) → trả URL ký có hạn dùng: một để xem trực tiếp, một để tải về.
"""
import logging
from pathlib import PurePosixPath

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models.learning_resource import LearningResource
from app.models.lesson import Lesson
from app.models.resource_usage import (
    TARGET_CATEGORY,
    TARGET_LESSON,
    TARGET_VOCABULARY,
    USAGE_APPROVED,
    ResourceUsage,
)
from app.models.vocabulary import Vocabulary
from app.service.media_storage_service import media_storage_service
from app.service.student_lesson_progress_service import StudentLessonNotFoundError

logger = logging.getLogger(__name__)

# Phạm vi rộng hơn đứng trước: học liệu gắn ở nhiều nơi hiển thị theo phạm vi rộng nhất.
_SCOPE_ORDER = {TARGET_CATEGORY: 0, TARGET_LESSON: 1, TARGET_VOCABULARY: 2}


def _download_name(resource: LearningResource) -> str:
    """Tên file khi tải về: tên học liệu + đuôi file gốc (nếu tên chưa có)."""
    suffix = PurePosixPath(resource.object_key).suffix.lower()
    name = (resource.name or "hoc-lieu").strip().replace("/", "-").replace("\\", "-") or "hoc-lieu"
    return name if not suffix or name.lower().endswith(suffix) else f"{name}{suffix}"


class StudentLessonResourceService:
    def __init__(self, storage=media_storage_service):
        self.storage = storage

    def lesson_resources(self, db: Session, lesson_id: int) -> list[dict]:
        lesson = (
            db.query(Lesson)
            .filter(Lesson.id == lesson_id, Lesson.approval_status == "approved", Lesson.is_active.is_(True))
            .first()
        )
        if lesson is None:
            raise StudentLessonNotFoundError()

        vocab_ids = [
            vid for (vid,) in db.query(Vocabulary.id)
            .filter(Vocabulary.lesson_id == lesson.id, Vocabulary.approval_status == "approved")
            .all()
        ]
        targets = [and_(ResourceUsage.target_type == TARGET_LESSON, ResourceUsage.target_id == lesson.id)]
        if lesson.category_id is not None:
            targets.append(and_(ResourceUsage.target_type == TARGET_CATEGORY, ResourceUsage.target_id == lesson.category_id))
        if vocab_ids:
            targets.append(and_(ResourceUsage.target_type == TARGET_VOCABULARY, ResourceUsage.target_id.in_(vocab_ids)))

        rows = (
            db.query(ResourceUsage, LearningResource)
            .join(LearningResource, LearningResource.id == ResourceUsage.resource_id)
            .filter(
                ResourceUsage.status == USAGE_APPROVED,
                LearningResource.reject_status.is_(False),
                or_(*targets),
            )
            .order_by(LearningResource.created_at.asc(), LearningResource.id.asc())
            .all()
        )

        items: dict[int, dict] = {}
        for usage, resource in rows:
            item = items.get(resource.id)
            if item is None:
                urls = self._urls(resource)
                if urls is None:
                    continue
                item = items[resource.id] = {
                    "id": resource.id,
                    "name": resource.name,
                    "resource_type": resource.resource_type,
                    "mime_type": resource.mime_type,
                    "file_size": resource.file_size,
                    "scope": usage.target_type,
                    "vocabulary_ids": [],
                    **urls,
                }
            if usage.target_type == TARGET_VOCABULARY:
                item["vocabulary_ids"].append(usage.target_id)
            if _SCOPE_ORDER[usage.target_type] < _SCOPE_ORDER[item["scope"]]:
                item["scope"] = usage.target_type

        result = list(items.values())
        for item in result:
            item["vocabulary_ids"].sort()
            if item["scope"] != TARGET_VOCABULARY:
                item["vocabulary_ids"] = []  # đã dùng chung cho cả bài
        result.sort(key=lambda item: _SCOPE_ORDER[item["scope"]])
        return result

    def _urls(self, resource: LearningResource) -> dict | None:
        try:
            name = _download_name(resource)
            return {
                "url": self.storage.sign_url(resource.object_key, name, False),
                "download_url": self.storage.sign_url(resource.object_key, name, True),
            }
        except Exception:
            logger.exception("Cannot sign learning resource %s for student.", resource.id)
            return None


student_lesson_resource_service = StudentLessonResourceService()
