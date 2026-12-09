"""Kho học liệu của Expert: liệt kê, tạo mới, đính kèm vào chủ đề / từ vựng và gửi duyệt lại."""
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse, PaginationInfo
from app.schemas.learning_resource_schema import (
    AttachRequest,
    AttachVocabularyOption,
    LearningResourceItem,
    LearningResourceTypeCount,
)
from app.service.learning_resource_service import LearningResourceError, learning_resource_service

learning_resource_router = APIRouter(prefix="/expert/learning-resources", tags=["Expert learning resources"])

ResourceTypeParam = Literal["DOCUMENT", "SPREADSHEET", "IMAGE", "VIDEO", "AUDIO", "ARCHIVE"]
StatusParam = Literal["UNUSED", "PENDING", "APPROVED", "REJECTED"]


def _http_error(error: LearningResourceError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.message)


@learning_resource_router.get(
    "",
    response_model=DataResponse[list[LearningResourceItem]],
    summary="Danh sách học liệu của Expert đang đăng nhập",
)
def list_learning_resources(
    resource_type: ResourceTypeParam | None = Query(None),
    status_filter: StatusParam | None = Query(None, alias="status"),
    category_id: int | None = Query(None, ge=1, description="Lọc theo chủ đề"),
    lesson_id: int | None = Query(None, ge=1, description="Lọc theo bài học"),
    search: str | None = Query(None, max_length=255),
    skip: int = Query(0, ge=0),
    limit: int = Query(12, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    data, pagination = learning_resource_service.list(
        db,
        current_user.id,
        resource_type=resource_type,
        status=status_filter,
        category_id=category_id,
        lesson_id=lesson_id,
        search=search,
        skip=skip,
        limit=limit,
    )
    return DataResponse(data=data, pagination=PaginationInfo(**pagination))


@learning_resource_router.get(
    "/summary",
    response_model=DataResponse[list[LearningResourceTypeCount]],
    summary="Số học liệu theo từng loại",
)
def learning_resource_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    return DataResponse(data=learning_resource_service.summary(db, current_user.id))


@learning_resource_router.post(
    "",
    response_model=DataResponse[LearningResourceItem],
    status_code=status.HTTP_201_CREATED,
    summary="Tạo học liệu (upload file lên MinIO)",
)
async def create_learning_resource(
    name: str = Form(..., min_length=1, max_length=255),
    resource_type: ResourceTypeParam = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    try:
        item = await learning_resource_service.create(db, current_user.id, name, resource_type, file)
    except LearningResourceError as error:
        raise _http_error(error) from error
    return DataResponse.custom_response(data=item, code="201", message="Tạo học liệu thành công.")


@learning_resource_router.patch(
    "/{resource_id}",
    response_model=DataResponse[LearningResourceItem],
    summary="Cập nhật tên và/hoặc thay file học liệu",
)
async def update_learning_resource(
    resource_id: int,
    name: str | None = Form(None, max_length=255),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    try:
        item = await learning_resource_service.update(db, current_user.id, resource_id, name, file)
    except LearningResourceError as error:
        raise _http_error(error) from error
    return DataResponse.custom_response(data=item, message="Đã cập nhật học liệu.")


@learning_resource_router.delete(
    "/{resource_id}",
    response_model=DataResponse[None],
    summary="Xóa học liệu (kèm các lần đính kèm) và file trên MinIO",
)
def delete_learning_resource(
    resource_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    try:
        learning_resource_service.delete(db, current_user.id, resource_id)
    except LearningResourceError as error:
        raise _http_error(error) from error
    return DataResponse.custom_response(data=None, message="Đã xóa học liệu.")


@learning_resource_router.get(
    "/categories/{category_id}/vocabularies",
    response_model=DataResponse[list[AttachVocabularyOption]],
    summary="Từ vựng trong một chủ đề, có thể lọc theo một bài học (để chọn khi đính kèm)",
)
def attach_vocabulary_options(
    category_id: int,
    search: str | None = Query(None, max_length=200),
    lesson_id: int | None = Query(None, ge=1, description="Chỉ lấy từ vựng của bài học này"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    try:
        return DataResponse(data=learning_resource_service.vocabulary_options(db, current_user, category_id, search, lesson_id))
    except LearningResourceError as error:
        raise _http_error(error) from error


@learning_resource_router.post(
    "/{resource_id}/attachments",
    response_model=DataResponse[LearningResourceItem],
    status_code=status.HTTP_201_CREATED,
    summary="Đính kèm học liệu vào chủ đề hoặc từ vựng (tạo yêu cầu duyệt)",
)
def attach_learning_resource(
    resource_id: int,
    payload: AttachRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    try:
        item = learning_resource_service.attach(db, current_user, resource_id, payload.target_type, payload.target_id)
    except LearningResourceError as error:
        raise _http_error(error) from error
    message = "Đã đính kèm học liệu." if item.status == "APPROVED" else "Đã gửi yêu cầu duyệt đính kèm."
    return DataResponse.custom_response(data=item, code="201", message=message)


@learning_resource_router.post(
    "/attachments/{usage_id}/resubmit",
    response_model=DataResponse[LearningResourceItem],
    summary="Gửi duyệt lại yêu cầu đính kèm đã bị từ chối",
)
def resubmit_attachment(
    usage_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    try:
        item = learning_resource_service.resubmit(db, current_user.id, usage_id)
    except LearningResourceError as error:
        raise _http_error(error) from error
    return DataResponse.custom_response(data=item, message="Đã gửi duyệt lại.")
