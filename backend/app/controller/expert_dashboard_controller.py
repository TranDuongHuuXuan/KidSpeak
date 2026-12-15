"""Dashboard giảng viên: GET /expert/dashboard."""
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse
from app.service.expert_dashboard_service import expert_dashboard_service

expert_dashboard_router = APIRouter(prefix="/expert/dashboard", tags=["Expert dashboard"])


class RecentCategory(BaseModel):
    id: int
    name: str
    lesson_count: int
    vocabulary_count: int
    updated_at: datetime


class ExpertDashboardOverview(BaseModel):
    category_count: int
    lesson_count: int
    vocabulary_count: int
    approved_vocabulary_count: int
    recent_categories: list[RecentCategory]


@expert_dashboard_router.get(
    "",
    response_model=DataResponse[ExpertDashboardOverview],
    summary="Số chủ đề, bài học, từ vựng của giảng viên và các chủ đề vừa cập nhật",
)
def overview(db: Session = Depends(get_db), current_user: User = Depends(require_roles("EXPERT"))):
    return DataResponse(data=expert_dashboard_service.overview(db, current_user))
