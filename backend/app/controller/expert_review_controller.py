"""Đánh giá giảng viên: giảng viên xem đánh giá về mình, admin kiểm duyệt.

API phía học viên nằm ở student_expert_controller (/student/experts/{id}/reviews).
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse
from app.schemas.expert_review_schema import (
    AdminReviewItem,
    AdminReviewList,
    AdminReviewStatus,
    ExpertReviewView,
    VisibilityInput,
)
from app.service.expert_review_service import ExpertReviewError, expert_review_service as service

expert_review_router = APIRouter(prefix="/expert/reviews", tags=["Expert reviews"])
admin_expert_review_router = APIRouter(prefix="/admin/expert-reviews", tags=["Admin expert reviews"])


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ExpertReviewError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error


@expert_review_router.get(
    "",
    response_model=DataResponse[ExpertReviewView],
    summary="Giảng viên xem điểm và các đánh giá đang hiển thị về mình",
)
def my_reviews(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    return DataResponse(data=service.expert_view(db, current_user, skip, limit))


@admin_expert_review_router.get(
    "",
    response_model=DataResponse[AdminReviewList],
    summary="Mọi đánh giá giảng viên (lọc theo trạng thái, giảng viên, số sao, nội dung)",
)
def admin_list(
    status: AdminReviewStatus = Query("all"),
    expert_id: int | None = Query(None, ge=1),
    rating: int | None = Query(None, ge=1, le=5),
    search: str | None = Query(None, max_length=100),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("ADMIN")),
):
    items, pagination, totals = service.admin_list(
        db, status=status, expert_id=expert_id, rating=rating, search=search, skip=skip, limit=limit
    )
    return DataResponse(data={"items": items, "pagination": pagination, "totals": totals})


@admin_expert_review_router.patch(
    "/{review_id}/visibility",
    response_model=DataResponse[AdminReviewItem],
    summary="Ẩn / hiện một đánh giá (ẩn thì báo cho học viên đã viết)",
)
def set_visibility(
    review_id: int,
    payload: VisibilityInput,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("ADMIN")),
):
    data = _call(service.admin_set_hidden, db, review_id, payload.is_hidden, payload.reason)
    return DataResponse(data=data, message="Đã ẩn đánh giá." if payload.is_hidden else "Đã hiện lại đánh giá.")


@admin_expert_review_router.delete(
    "/{review_id}",
    response_model=DataResponse[None],
    summary="Xóa hẳn một đánh giá",
)
def delete_review(
    review_id: int,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("ADMIN")),
):
    _call(service.admin_delete, db, review_id)
    return DataResponse(data=None, message="Đã xóa đánh giá.")
