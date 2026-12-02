"""Admin duyệt yêu cầu đính kèm học liệu của Expert (hình ảnh, âm thanh, video)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse, PaginationInfo
from app.schemas.learning_resource_schema import RejectRequest, ResourceReviewItem
from app.service.learning_resource_service import LearningResourceError
from app.service.resource_review_service import resource_review_service

admin_resource_review_router = APIRouter(prefix="/admin/resource-requests", tags=["Admin resource review"])


def _http_error(error: LearningResourceError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.message)


@admin_resource_review_router.get(
    "",
    response_model=DataResponse[list[ResourceReviewItem]],
    summary="Danh sách yêu cầu đính kèm (chờ duyệt lên đầu)",
)
def list_requests(
    expert_name: str | None = Query(None, max_length=100),
    expert_email: str | None = Query(None, max_length=255),
    status_filter: Literal["PENDING", "APPROVED", "REJECTED"] | None = Query(None, alias="status"),
    resource_type: Literal["IMAGE", "AUDIO", "VIDEO"] | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(12, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("ADMIN")),
):
    data, pagination = resource_review_service.list(
        db,
        expert_name=expert_name,
        expert_email=expert_email,
        status=status_filter,
        resource_type=resource_type,
        skip=skip,
        limit=limit,
    )
    return DataResponse(data=data, pagination=PaginationInfo(**pagination))


@admin_resource_review_router.get(
    "/pending-count",
    response_model=DataResponse[dict],
    summary="Số yêu cầu đang chờ duyệt (badge sidebar)",
)
def pending_count(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("ADMIN")),
):
    return DataResponse(data={"count": resource_review_service.pending_count(db)})


@admin_resource_review_router.post(
    "/{usage_id}/approve",
    response_model=DataResponse[ResourceReviewItem],
    summary="Duyệt yêu cầu đính kèm",
)
def approve_request(
    usage_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
):
    try:
        item = resource_review_service.approve(db, admin.id, usage_id)
    except LearningResourceError as error:
        raise _http_error(error) from error
    return DataResponse.custom_response(data=item, message="Đã duyệt học liệu.")


@admin_resource_review_router.post(
    "/{usage_id}/reject",
    response_model=DataResponse[ResourceReviewItem],
    summary="Từ chối yêu cầu đính kèm (bắt buộc lý do)",
)
def reject_request(
    usage_id: int,
    payload: RejectRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
):
    try:
        item = resource_review_service.reject(db, admin.id, usage_id, payload.reason)
    except LearningResourceError as error:
        raise _http_error(error) from error
    return DataResponse.custom_response(data=item, message="Đã từ chối học liệu.")
