"""API "Đăng ký giáo viên học tập" cho học viên."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse, PaginationInfo
from app.schemas.student_expert_schema import (
    EnrollmentResult,
    StudentExpertDetail,
    StudentExpertItem,
    StudentExpertLesson,
    StudentExpertLessonPreview,
)
from app.schemas.expert_review_schema import (
    DeleteReviewResult,
    ReviewInput,
    SaveReviewResult,
    StudentReviewView,
)
from app.service.expert_review_service import ExpertReviewError, expert_review_service
from app.service.student_expert_service import StudentExpertError, student_expert_service as service

student_expert_router = APIRouter(prefix="/student/experts", tags=["Student experts"])

student_only = require_roles("STUDENT")


def _call(fn, *args):
    try:
        return fn(*args)
    except (StudentExpertError, ExpertReviewError) as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error


@student_expert_router.get(
    "",
    response_model=DataResponse[list[StudentExpertItem]],
    summary="Danh sách giảng viên (tìm theo tên, phân trang) kèm trạng thái tham gia",
)
def list_experts(
    search: str | None = Query(None, max_length=100),
    min_rating: float | None = Query(None, ge=1, le=5, description="Chỉ giảng viên có điểm trung bình từ mức này"),
    skip: int = Query(0, ge=0),
    limit: int = Query(12, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(student_only),
):
    data, pagination = service.list_experts(db, current_user, search, skip, limit, min_rating)
    return DataResponse(data=data, pagination=PaginationInfo(**pagination))


@student_expert_router.get(
    "/{expert_id}",
    response_model=DataResponse[StudentExpertDetail],
    summary="Chi tiết giảng viên + danh mục có bài học công khai",
)
def get_expert(expert_id: int, db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    return DataResponse(data=_call(service.get_expert, db, current_user, expert_id))


@student_expert_router.get(
    "/{expert_id}/categories/{category_id}/lessons",
    response_model=DataResponse[list[StudentExpertLesson]],
    summary="Bài học công khai của giảng viên trong một danh mục",
)
def list_category_lessons(
    expert_id: int,
    category_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(student_only),
):
    return DataResponse(data=_call(service.list_category_lessons, db, current_user, expert_id, category_id))


@student_expert_router.get(
    "/{expert_id}/lessons/{lesson_id}",
    response_model=DataResponse[StudentExpertLessonPreview],
    summary="Xem trước bài học (chỉ bài đã duyệt, chỉ từ vựng đã duyệt)",
)
def lesson_preview(
    expert_id: int,
    lesson_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(student_only),
):
    return DataResponse(data=_call(service.lesson_preview, db, current_user, expert_id, lesson_id))


@student_expert_router.post(
    "/{expert_id}/enroll",
    response_model=DataResponse[EnrollmentResult],
    summary="Tham gia lớp của giảng viên (tạo liên kết ngay, gọi lại không tạo trùng)",
)
def enroll(expert_id: int, db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    return DataResponse(data=_call(service.enroll, db, current_user, expert_id))


# ── Đánh giá giảng viên ─────────────────────────────────────────────────────

@student_expert_router.get(
    "/{expert_id}/reviews",
    response_model=DataResponse[StudentReviewView],
    summary="Điểm, đánh giá của chính học viên và các đánh giá đang hiển thị về giảng viên",
)
def expert_reviews(
    expert_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(student_only),
):
    _call(service._visible_expert, db, current_user, expert_id)
    return DataResponse(data=expert_review_service.student_view(db, current_user, expert_id, skip, limit))


@student_expert_router.put(
    "/{expert_id}/reviews/me",
    response_model=DataResponse[SaveReviewResult],
    summary="Gửi hoặc sửa đánh giá của học viên (phải đã tham gia lớp)",
)
def save_my_review(
    expert_id: int,
    payload: ReviewInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(student_only),
):
    _call(service._visible_expert, db, current_user, expert_id)
    data = _call(expert_review_service.save_my_review, db, current_user, expert_id, payload.rating, payload.comment)
    return DataResponse(data=data, message="Đã gửi đánh giá." if data["created"] else "Đã cập nhật đánh giá.")


@student_expert_router.delete(
    "/{expert_id}/reviews/me",
    response_model=DataResponse[DeleteReviewResult],
    summary="Học viên xóa đánh giá của mình",
)
def delete_my_review(expert_id: int, db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    data = _call(expert_review_service.delete_my_review, db, current_user, expert_id)
    return DataResponse(data=data, message="Đã xóa đánh giá.")
