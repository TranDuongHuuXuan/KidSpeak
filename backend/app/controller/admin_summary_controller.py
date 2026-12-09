"""Admin summary controller — dữ liệu cho trang "Tổng hợp" của Admin."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.schemas.base_schema import DataResponse
from app.service.admin_summary_service import admin_summary_service

admin_summary_router = APIRouter(
    prefix="/admin/summary",
    tags=["Admin summary"],
    dependencies=[Depends(require_roles("ADMIN"))],
)


@admin_summary_router.get("/pending", response_model=DataResponse[dict])
def get_pending_counts(db: Session = Depends(get_db)):
    """Số việc đang chờ Admin xử lý — chuông trên header (gọi định kỳ, chỉ đếm)."""
    return DataResponse(data=admin_summary_service.pending_counts(db))


@admin_summary_router.get("", response_model=DataResponse[dict])
def get_summary(
    db: Session = Depends(get_db),
    attention_limit: int = Query(20, ge=1, le=100),
    activity_limit: int = Query(15, ge=1, le=50),
):
    """Thống kê bài học/từ vựng, từ cần xử lý audio, kiểm duyệt và hoạt động gần đây."""
    return DataResponse(
        data=admin_summary_service.summary(
            db, attention_limit=attention_limit, activity_limit=activity_limit
        )
    )
