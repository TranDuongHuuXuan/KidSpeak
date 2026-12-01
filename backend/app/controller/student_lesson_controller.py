"""Student-facing lesson endpoints – only approved & active lessons."""
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.schemas.base_schema import DataResponse, PaginationInfo
from app.schemas.lesson_schema import LessonLevel, LessonResponse
from app.service.lesson_service import lesson_service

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
