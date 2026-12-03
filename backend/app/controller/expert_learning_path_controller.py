"""API lộ trình học tập dành cho giảng viên (Expert)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse
from app.schemas.learning_path_schema import (
    AssignLevelInput,
    LearningPathDetail,
    LearningPathItem,
    LearningPathUpdateInput,
    PathTopicsInput,
    PersonalPathCreateInput,
    SelectableLessonItem,
    StudentPathProgress,
)
from app.service.expert_learning_path_service import (
    LearningPathError,
    expert_learning_path_service as service,
)

expert_learning_path_router = APIRouter(prefix="/expert", tags=["Expert learning paths"])

expert_only = require_roles("EXPERT")


def _call(fn, *args):
    try:
        return fn(*args)
    except LearningPathError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error


# ── Lộ trình ─────────────────────────────────────────────────────────────────
@expert_learning_path_router.get(
    "/learning-paths",
    response_model=DataResponse[list[LearningPathItem]],
    summary="Danh sách lộ trình của giảng viên (3 lộ trình chuẩn + lộ trình riêng)",
)
def list_paths(
    path_type: Literal["STANDARD", "PERSONAL"] | None = Query(None),
    student_id: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(expert_only),
):
    return DataResponse(data=_call(service.list_paths, db, current_user, path_type, student_id))


@expert_learning_path_router.get(
    "/learning-paths/selectable-lessons",
    response_model=DataResponse[list[SelectableLessonItem]],
    summary="Bài học được phép đưa vào lộ trình (của mình hoặc dùng chung, đã duyệt)",
)
def selectable_lessons(
    search: str | None = Query(None, max_length=300),
    db: Session = Depends(get_db),
    current_user: User = Depends(expert_only),
):
    return DataResponse(data=service.selectable_lessons(db, current_user, search))


@expert_learning_path_router.post(
    "/learning-paths/personal",
    response_model=DataResponse[LearningPathDetail],
    status_code=201,
    summary="Tạo lộ trình riêng cho một học viên (tối đa 3 lộ trình chưa lưu trữ)",
)
def create_personal(
    data: PersonalPathCreateInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(expert_only),
):
    return DataResponse(data=_call(service.create_personal, db, current_user, data))


@expert_learning_path_router.get(
    "/learning-paths/{path_id}",
    response_model=DataResponse[LearningPathDetail],
    summary="Chi tiết lộ trình kèm danh sách bài học",
)
def get_path(path_id: int, db: Session = Depends(get_db), current_user: User = Depends(expert_only)):
    return DataResponse(data=_call(service.get_path, db, current_user, path_id))


@expert_learning_path_router.patch(
    "/learning-paths/{path_id}",
    response_model=DataResponse[LearningPathDetail],
    summary="Sửa thông tin lộ trình",
)
def update_path(
    path_id: int,
    data: LearningPathUpdateInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(expert_only),
):
    return DataResponse(data=_call(service.update_path, db, current_user, path_id, data))


@expert_learning_path_router.put(
    "/learning-paths/{path_id}/topics",
    response_model=DataResponse[LearningPathDetail],
    summary="Cập nhật danh sách bài học (thêm / xóa / sắp xếp / đánh dấu bài mở rộng)",
)
def replace_topics(
    path_id: int,
    data: PathTopicsInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(expert_only),
):
    return DataResponse(data=_call(service.replace_topics, db, current_user, path_id, data.topics))


@expert_learning_path_router.post(
    "/learning-paths/{path_id}/archive",
    response_model=DataResponse[LearningPathDetail],
    summary="Lưu trữ lộ trình riêng",
)
def archive_path(path_id: int, db: Session = Depends(get_db), current_user: User = Depends(expert_only)):
    return DataResponse(data=_call(service.archive_personal, db, current_user, path_id))


# ── Học viên ─────────────────────────────────────────────────────────────────
@expert_learning_path_router.post(
    "/students/{student_id}/learning-paths/level",
    response_model=DataResponse[list[StudentPathProgress]],
    summary="Gán cấp độ đầu vào cho học viên mới (cấp thấp hơn → SKIPPED)",
)
def assign_level(
    student_id: int,
    data: AssignLevelInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(expert_only),
):
    return DataResponse(data=_call(service.assign_level, db, current_user, student_id, data.level))


@expert_learning_path_router.get(
    "/students/{student_id}/learning-paths",
    response_model=DataResponse[list[StudentPathProgress]],
    summary="Tiến độ của học viên theo từng lộ trình",
)
def student_progress(student_id: int, db: Session = Depends(get_db), current_user: User = Depends(expert_only)):
    return DataResponse(data=_call(service.student_progress, db, current_user, student_id))
