"""Admin › Thông báo: soạn, gửi, thu hồi bản tin tới học viên / giảng viên."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.announcement_schema import AnnouncementInput, AnnouncementItem, Audience
from app.schemas.base_schema import DataResponse, PaginationInfo
from app.service.announcement_service import AnnouncementError, announcement_service
from app.service.learning_resource_service import pagination_info

admin_announcement_router = APIRouter(
    prefix="/admin/announcements",
    tags=["Admin announcements"],
    dependencies=[Depends(require_roles("ADMIN"))],
)


def _http_error(error: AnnouncementError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.message)


@admin_announcement_router.get("", response_model=DataResponse[list[AnnouncementItem]], summary="Danh sách thông báo")
def list_announcements(
    q: str | None = Query(None, max_length=200),
    status: Literal["draft", "sent"] | None = Query(None),
    audience: Audience | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    items, total = announcement_service.list(db, q=q, status=status, audience=audience, skip=skip, limit=limit)
    return DataResponse(data=items, pagination=PaginationInfo(**pagination_info(skip, limit, total)))


@admin_announcement_router.get("/audience-count", response_model=DataResponse[dict], summary="Số người sẽ nhận")
def audience_count(audience: Audience = Query(...), db: Session = Depends(get_db)):
    return DataResponse(data={"audience": audience, "count": announcement_service.audience_count(db, audience)})


@admin_announcement_router.post("", response_model=DataResponse[AnnouncementItem], status_code=201, summary="Tạo bản nháp")
def create_announcement(
    data: AnnouncementInput,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("ADMIN")),
):
    try:
        item = announcement_service.create(db, admin, data)
    except AnnouncementError as error:
        raise _http_error(error) from None
    return DataResponse(data=item, code="201", message="Đã lưu bản nháp.")


@admin_announcement_router.patch("/{announcement_id}", response_model=DataResponse[AnnouncementItem], summary="Sửa bản nháp")
def update_announcement(announcement_id: int, data: AnnouncementInput, db: Session = Depends(get_db)):
    try:
        item = announcement_service.update(db, announcement_id, data)
    except AnnouncementError as error:
        raise _http_error(error) from None
    return DataResponse(data=item, message="Đã cập nhật thông báo.")


@admin_announcement_router.delete("/{announcement_id}", response_model=DataResponse[dict], summary="Xóa bản nháp")
def delete_announcement(announcement_id: int, db: Session = Depends(get_db)):
    try:
        announcement_service.delete(db, announcement_id)
    except AnnouncementError as error:
        raise _http_error(error) from None
    return DataResponse(data={"id": announcement_id}, message="Đã xóa thông báo.")


@admin_announcement_router.post("/{announcement_id}/send", response_model=DataResponse[AnnouncementItem], summary="Gửi thông báo")
def send_announcement(announcement_id: int, db: Session = Depends(get_db)):
    try:
        item = announcement_service.send(db, announcement_id)
    except AnnouncementError as error:
        raise _http_error(error) from None
    return DataResponse(data=item, message=f"Đã gửi tới {item['recipient_count']} người.")


@admin_announcement_router.post("/{announcement_id}/recall", response_model=DataResponse[AnnouncementItem], summary="Thu hồi thông báo")
def recall_announcement(announcement_id: int, db: Session = Depends(get_db)):
    try:
        item = announcement_service.recall(db, announcement_id)
    except AnnouncementError as error:
        raise _http_error(error) from None
    return DataResponse(data=item, message="Đã thu hồi thông báo.")
