"""Student-facing lesson endpoints – only approved & active lessons."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse, PaginationInfo
from app.schemas.lesson_schema import LessonLevel, LessonResponse
from app.schemas.student_lesson_schema import (
    PracticeAttempt,
    StudentLessonDetail,
    StudentLessonProgress,
    StudentLessonResource,
)
from app.service.lesson_service import lesson_service
from app.service.student_lesson_progress_service import (
    StudentLessonNotFoundError,
    student_lesson_progress_service as progress_service,
)
from app.service.student_lesson_resource_service import student_lesson_resource_service

student_only = require_roles("STUDENT")

student_lesson_router = APIRouter(
    prefix="/student/lessons",
    tags=["Student lessons"],
    dependencies=[Depends(require_roles("STUDENT"))],
)


@student_lesson_router.get("", response_model=DataResponse[list[LessonResponse]])
async def list_active_lessons(
    request: Request,
    db: Session = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    category_id: int | None = Query(None, ge=1),
    level: LessonLevel | None = None,
    search: str | None = Query(None, max_length=300),
):
    data, pagination = await lesson_service.list_active_lessons(
        db,
        skip=skip,
        limit=limit,
        category_id=category_id,
        level=level,
        search=search,
    )
    return DataResponse(data=data, pagination=PaginationInfo(**pagination))


# Đặt TRƯỚC "/{lesson_id}" để "progress" / "practice-history" không bị hiểu là id.
@student_lesson_router.get(
    "/progress",
    response_model=DataResponse[list[StudentLessonProgress]],
    summary="Tiến độ của học viên trên mọi bài đang mở (số từ, từ đã học, điểm TB, trạng thái)",
)
def lessons_progress(db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    return DataResponse(data=progress_service.progress_overview(db, current_user))


@student_lesson_router.get(
    "/practice-history",
    response_model=DataResponse[list[PracticeAttempt]],
    summary="Các lượt luyện phát âm gần nhất (mới nhất trước) kèm điểm thành phần",
)
def practice_history(
    limit: int = Query(500, ge=1, le=2000),
    db: Session = Depends(get_db),
    current_user: User = Depends(student_only),
):
    return DataResponse(data=progress_service.practice_history(db, current_user, limit))


@student_lesson_router.get(
    "/{lesson_id}",
    response_model=DataResponse[StudentLessonDetail],
    summary="Chi tiết một bài đang mở: từ vựng đã duyệt (kèm audio) và tiến độ từng từ của học viên",
)
def lesson_detail(lesson_id: int, db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    try:
        return DataResponse(data=progress_service.lesson_detail(db, current_user, lesson_id))
    except StudentLessonNotFoundError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error


@student_lesson_router.get(
    "/{lesson_id}/resources",
    response_model=DataResponse[list[StudentLessonResource]],
    summary="Tài liệu đính kèm đã duyệt của bài (chủ đề, bài học, từng từ vựng) kèm URL xem / tải về",
)
def lesson_resources(lesson_id: int, db: Session = Depends(get_db)):
    try:
        return DataResponse(data=student_lesson_resource_service.lesson_resources(db, lesson_id))
    except StudentLessonNotFoundError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error
