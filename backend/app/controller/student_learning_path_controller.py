"""API lộ trình học tập dành cho học viên."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse
from app.service.expert_learning_path_service import LearningPathError
from app.service.student_learning_path_service import student_learning_path_service as service

student_learning_path_router = APIRouter(prefix="/student/learning-paths", tags=["Student learning paths"])

student_only = require_roles("STUDENT")


def _call(fn, *args):
    try:
        return fn(*args)
    except LearningPathError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error


@student_learning_path_router.get(
    "",
    response_model=DataResponse[dict],
    summary="Lộ trình nhóm theo giảng viên: thanh cấp độ, lộ trình riêng, thẻ Học tiếp nào",
)
def overview(db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    return DataResponse(data=service.overview(db, current_user))


@student_learning_path_router.get(
    "/{path_id}",
    response_model=DataResponse[dict],
    summary="Chi tiết lộ trình: bài chính (khóa / mở / xong) và bài mở rộng",
)
def detail(path_id: int, db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    return DataResponse(data=_call(service.detail, db, current_user, path_id))


@student_learning_path_router.get(
    "/{path_id}/topics/{topic_id}",
    response_model=DataResponse[dict],
    summary="Vào một bài trong lộ trình (403 nếu bài / cấp độ đang khóa)",
)
def topic(path_id: int, topic_id: int, db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    return DataResponse(data=_call(service.topic, db, current_user, path_id, topic_id))
