"""API thành tích của học viên: chuỗi ngày học, huy hiệu, mục tiêu tuần, hoạt động."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.models.user import User
from app.schemas.base_schema import DataResponse
from app.schemas.student_achievement_schema import (
    AchievementSummary,
    ActivityDay,
    BadgeItem,
    PronunciationProgress,
    RecentPractice,
    WeeklyGoal,
)
from app.service.student_achievement_service import student_achievement_service as service

student_achievement_router = APIRouter(prefix="/student/achievements", tags=["Student achievements"])

student_only = require_roles("STUDENT")


@student_achievement_router.get(
    "/summary",
    response_model=DataResponse[AchievementSummary],
    summary="Số từ đã luyện, chuỗi ngày học liên tiếp, số huy hiệu đã đạt",
)
def summary(db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    return DataResponse(data=service.summary(db, current_user))


@student_achievement_router.get(
    "/badges",
    response_model=DataResponse[list[BadgeItem]],
    summary="Toàn bộ huy hiệu: đã đạt (kèm thời điểm) hoặc tiến độ còn lại",
)
def badges(db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    return DataResponse(data=service.badges(db, current_user))


@student_achievement_router.get(
    "/weekly-goal",
    response_model=DataResponse[WeeklyGoal],
    summary="Mục tiêu tuần này: số từ đã luyện / chỉ tiêu, các ngày đã học trong tuần",
)
def weekly_goal(db: Session = Depends(get_db), current_user: User = Depends(student_only)):
    return DataResponse(data=service.weekly_goal(db, current_user))


@student_achievement_router.get(
    "/recent",
    response_model=DataResponse[list[RecentPractice]],
    summary="Hoạt động gần đây: các lần luyện phát âm mới nhất",
)
def recent(
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(student_only),
):
    return DataResponse(data=service.recent_practices(db, current_user, limit))


@student_achievement_router.get(
    "/pronunciation",
    response_model=DataResponse[PronunciationProgress],
    summary="Tiến bộ phát âm: điểm TB theo ngày, số từ tốt / cần luyện, điểm từng thành phần",
)
def pronunciation(
    days: int = Query(7, ge=1, le=366),
    db: Session = Depends(get_db),
    current_user: User = Depends(student_only),
):
    return DataResponse(data=service.pronunciation(db, current_user, days))


@student_achievement_router.get(
    "/activity",
    response_model=DataResponse[list[ActivityDay]],
    summary="Lịch sử học theo ngày (lượt luyện + bài hoàn thành) trong N ngày gần nhất",
)
def activity(
    days: int = Query(84, ge=1, le=366),
    db: Session = Depends(get_db),
    current_user: User = Depends(student_only),
):
    return DataResponse(data=service.activity(db, current_user, days))
