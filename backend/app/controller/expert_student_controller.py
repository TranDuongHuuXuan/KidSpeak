"""Expert-facing endpoint: danh sách học viên đang được phân công (chỉ đọc)."""
import math

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.student_teacher import StudentTeacher
from app.models.user import User
from app.repository.expert_student_repository import expert_student_repository
from app.schemas.base_schema import DataResponse, PaginationInfo
from app.schemas.expert_student_schema import ExpertStudentItem
from app.utils.avatar_url import resolve_avatar_url

expert_student_router = APIRouter(prefix="/expert/students", tags=["Expert students"])


@expert_student_router.get(
    "",
    response_model=DataResponse[list[ExpertStudentItem]],
    summary="Danh sách học viên của Expert đang đăng nhập",
)
def list_my_students(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    rows, total = expert_student_repository.list_for_teacher(
        db, teacher_id=current_user.id, skip=skip, limit=limit,
    )
    data = [
        ExpertStudentItem(
            id=student.id,
            full_name=student.full_name,
            email=student.email,
            avatar_url=resolve_avatar_url(student.id, student.avatar),
            is_active=student.is_active,
            enrolled_at=link.created_at,
        )
        for student, link in rows
    ]
    total_pages = max(1, math.ceil(total / limit))
    current_page = skip // limit + 1
    pagination = PaginationInfo(
        skip=skip,
        limit=limit,
        total=total,
        current_page=current_page,
        total_pages=total_pages,
        has_next=skip + limit < total,
        has_prev=skip > 0,
    )
    return DataResponse(data=data, pagination=pagination)


@expert_student_router.get(
    "/{student_id}",
    response_model=DataResponse[ExpertStudentItem],
    summary="Thông tin một học viên Expert đang phụ trách",
)
def get_my_student(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXPERT")),
):
    row = (
        db.query(User, StudentTeacher)
        .join(StudentTeacher, StudentTeacher.student_id == User.id)
        .filter(StudentTeacher.teacher_id == current_user.id, User.id == student_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Học viên này không do bạn phụ trách.")
    student, link = row
    return DataResponse(data=ExpertStudentItem(
        id=student.id,
        full_name=student.full_name,
        email=student.email,
        avatar_url=resolve_avatar_url(student.id, student.avatar),
        is_active=student.is_active,
        enrolled_at=link.created_at,
    ))
