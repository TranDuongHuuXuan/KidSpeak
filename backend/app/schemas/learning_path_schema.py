from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

PathLevel = Literal["BASIC", "INTERMEDIATE", "ADVANCED"]
PathType = Literal["STANDARD", "PERSONAL"]
PathStatus = Literal["DRAFT", "ACTIVE", "ARCHIVED"]


# ── Input ────────────────────────────────────────────────────────────────────
class LearningPathUpdateInput(BaseModel):
    """Sửa thông tin lộ trình. Trường không gửi = giữ nguyên."""

    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    goal: Optional[str] = None
    duration: Optional[int] = Field(None, gt=0, description="Thời lượng dự kiến (tuần)")
    # Chỉ lộ trình cá nhân đổi được DRAFT ↔ ACTIVE; lưu trữ dùng API /archive.
    status: Optional[Literal["DRAFT", "ACTIVE"]] = None


class PersonalPathCreateInput(BaseModel):
    student_id: int = Field(..., ge=1)
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    goal: Optional[str] = None
    duration: Optional[int] = Field(None, gt=0)
    level: Optional[PathLevel] = None


class PathTopicInput(BaseModel):
    lesson_id: int = Field(..., ge=1)
    is_optional: bool = False


class PathTopicsInput(BaseModel):
    """Danh sách bài học MỚI của lộ trình. Thứ tự trong mảng = thứ tự học."""

    topics: list[PathTopicInput] = Field(default_factory=list, max_length=200)


class AssignLevelInput(BaseModel):
    level: PathLevel


# ── Output ───────────────────────────────────────────────────────────────────
class PathTopicItem(BaseModel):
    id: int
    lesson_id: int
    lesson_title: str
    order: int
    is_optional: bool


class LearningPathItem(BaseModel):
    id: int
    expert_id: int
    path_type: PathType
    level: Optional[PathLevel]
    student_id: Optional[int]
    student_name: Optional[str] = None
    title: str
    description: Optional[str]
    goal: Optional[str]
    duration: Optional[int]
    status: PathStatus
    topic_count: int
    main_topic_count: int
    created_at: datetime
    updated_at: datetime


class LearningPathDetail(LearningPathItem):
    topics: list[PathTopicItem]
    recalculated_students: Optional[int] = None


class SelectableLessonItem(BaseModel):
    id: int
    title: str
    level: Optional[str]
    category_id: Optional[int]
    category_name: Optional[str]
    word_count: int
    # False = bài của bạn chưa đủ điều kiện; unavailable_reason giải thích lý do.
    selectable: bool = True
    unavailable_reason: Optional[str] = None


class TopicProgressItem(BaseModel):
    topic_id: int
    lesson_id: int
    lesson_title: str
    order: int
    is_optional: bool
    status: str
    is_locked: bool
    completed_words: int
    total_words: int
    avg_score: Optional[float]


class StudentPathProgress(BaseModel):
    enrollment_id: int
    path_id: int
    path_type: PathType
    level: Optional[PathLevel]
    title: str
    path_status: PathStatus
    status: str
    progress: float
    avg_score: Optional[float]
    current_topic_id: Optional[int]
    # False = lộ trình chưa có bài chính nào → giao diện hiện "Cô đang chuẩn bị nội dung".
    has_topics: bool
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    topics: list[TopicProgressItem]
