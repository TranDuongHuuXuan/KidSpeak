from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class ResourceUsageItem(BaseModel):
    """Một lần đính kèm (= một yêu cầu duyệt), kèm tên đích để hiển thị."""

    id: int
    target_type: str  # CATEGORY | LESSON | VOCABULARY
    target_id: int
    target_name: Optional[str] = None
    lesson_id: Optional[int] = None
    lesson_title: Optional[str] = None
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    status: str  # PENDING | APPROVED | REJECTED
    reject_reason: Optional[str] = None
    submitted_at: datetime
    reviewed_at: Optional[datetime] = None


class LearningResourceItem(BaseModel):
    id: int
    name: str
    resource_type: str
    mime_type: str
    file_size: int
    created_at: datetime
    # UNUSED nếu chưa đính kèm; còn lại = trạng thái của lần đính kèm / gửi duyệt gần nhất
    status: str
    reject_status: bool
    reject_reason: Optional[str] = None
    url: Optional[str] = None  # presigned URL tạm thời để xem trước
    usages: list[ResourceUsageItem] = []  # mới gửi trước


class LearningResourceTypeCount(BaseModel):
    resource_type: str
    count: int


class AttachRequest(BaseModel):
    # Đi theo cây nội dung: chủ đề → bài học → từ vựng; đính kèm được ở bất kỳ cấp nào.
    target_type: Literal["CATEGORY", "LESSON", "VOCABULARY"]
    target_id: int = Field(ge=1)


class AttachVocabularyOption(BaseModel):
    id: int
    word: str
    pronunciation: Optional[str] = None
    lesson_id: int
    lesson_title: str


# ── Admin: duyệt yêu cầu đính kèm ───────────────────────────────────────────
class ReviewResourceInfo(BaseModel):
    id: int
    name: str
    resource_type: str
    mime_type: str
    file_size: int
    created_at: datetime
    url: Optional[str] = None


class ReviewExpertInfo(BaseModel):
    id: int
    full_name: str
    email: str


class ResourceReviewItem(ResourceUsageItem):
    reviewer_name: Optional[str] = None
    resource: ReviewResourceInfo
    expert: ReviewExpertInfo


class RejectRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)
