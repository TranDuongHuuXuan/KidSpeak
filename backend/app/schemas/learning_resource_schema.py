from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class ResourceUsageItem(BaseModel):
    """Nơi học liệu đang được dùng (bài học hoặc từ vựng), kèm tên để hiển thị."""

    target_type: str  # LESSON | VOCABULARY
    target_id: int
    target_name: Optional[str] = None
    lesson_id: Optional[int] = None
    lesson_title: Optional[str] = None
    category_id: Optional[int] = None
    category_name: Optional[str] = None


class LearningResourceItem(BaseModel):
    id: int
    name: str
    resource_type: str
    mime_type: str
    file_size: int
    created_at: datetime
    status: str  # UNUSED | IN_USE | REJECTED (suy ra từ dữ liệu)
    reject_status: bool
    reject_reason: Optional[str] = None
    url: Optional[str] = None  # presigned URL tạm thời để xem trước
    usages: list[ResourceUsageItem] = []


class LearningResourceTypeCount(BaseModel):
    resource_type: str
    count: int
