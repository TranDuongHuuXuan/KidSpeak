"""Cấu hình hệ thống.

- GET  /system/status    — công khai: trạng thái bảo trì + trạng thái từng chức năng (frontend đọc định kỳ).
- GET  /admin/settings   — Admin: cấu hình đầy đủ + danh mục chức năng + người cập nhật cuối.
- PUT  /admin/settings   — Admin: cập nhật từng phần (bảo trì toàn hệ thống / trạng thái chức năng).
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.schemas.base_schema import DataResponse
from app.schemas.system_settings_schema import SystemSettingsUpdate
from app.service.system_settings_service import SystemSettingsError, system_settings_service

system_router = APIRouter(prefix="/system", tags=["System"])

admin_settings_router = APIRouter(
    prefix="/admin/settings",
    tags=["Admin settings"],
    dependencies=[Depends(require_roles("ADMIN"))],
)


@system_router.get("/status", response_model=DataResponse[dict])
def get_system_status(db: Session = Depends(get_db)):
    return DataResponse(data=system_settings_service.public_status(system_settings_service.safe_config(db)))


@admin_settings_router.get("", response_model=DataResponse[dict])
def get_settings(db: Session = Depends(get_db)):
    return DataResponse(data=system_settings_service.admin_view(db))


@admin_settings_router.put("", response_model=DataResponse[dict])
def update_settings(
    payload: SystemSettingsUpdate,
    db: Session = Depends(get_db),
    admin=Depends(require_roles("ADMIN")),
):
    try:
        data = system_settings_service.update(db, payload.model_dump(exclude_unset=True), admin)
    except SystemSettingsError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return DataResponse(data=data, message="Đã lưu cấu hình hệ thống.")
