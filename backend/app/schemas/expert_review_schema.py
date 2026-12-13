"""Schema cho chức năng học viên đánh giá giảng viên (xem app/service/expert_review_service.py)."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.base_schema import PaginationInfo


class ReviewSummary(BaseModel):
    average: Optional[float] = None  # None khi chưa có đánh giá hiển thị
    total: int
    distribution: dict[str, int]  # {"1": n, ..., "5": n}


class ReviewItem(BaseModel):
    id: int
    rating: int
    comment: Optional[str] = None
    author_name: str
    author_avatar_url: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None


class MyReview(ReviewItem):
    is_hidden: bool


class StudentReviewView(BaseModel):
    summary: ReviewSummary
    can_review: bool  # đã tham gia lớp → được đánh giá
    my_review: Optional[MyReview] = None
    items: list[ReviewItem]
    pagination: PaginationInfo


class ReviewInput(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=1000)


class SaveReviewResult(BaseModel):
    review: MyReview
    created: bool
    summary: ReviewSummary


class DeleteReviewResult(BaseModel):
    summary: ReviewSummary


class ExpertReviewView(BaseModel):
    summary: ReviewSummary
    items: list[ReviewItem]
    pagination: PaginationInfo


class AdminReviewItem(ReviewItem):
    author_id: int
    author_email: Optional[str] = None
    expert_id: int
    expert_name: Optional[str] = None
    is_hidden: bool
    hidden_reason: Optional[str] = None


class AdminReviewList(BaseModel):
    items: list[AdminReviewItem]
    pagination: PaginationInfo
    totals: dict[str, int]  # all / visible / hidden


class VisibilityInput(BaseModel):
    is_hidden: bool
    reason: Optional[str] = Field(None, max_length=500)


AdminReviewStatus = Literal["all", "visible", "hidden"]
