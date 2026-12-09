"""Đổi mật khẩu có xác nhận OTP qua email — mọi route đều yêu cầu đăng nhập (Bearer token).

GET  /auth/change-password            trạng thái (đang chờ mã? còn bao lâu được gửi lại?)
POST /auth/change-password/send-code  kiểm tra mật khẩu, gửi mã
POST /auth/change-password/verify     xác nhận mã → đổi mật khẩu, trả token mới
POST /auth/change-password/resend     gửi lại mã (mã cũ mất hiệu lực)

Lỗi nghiệp vụ trả 400/429/503 với detail = {code, message, ...}; không dùng 401 cho
"sai mật khẩu hiện tại" vì client coi 401 là hết phiên đăng nhập.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.base_schema import DataResponse
from app.schemas.change_password_schema import (
    ChangePasswordRequestSchema,
    ChangePasswordResultSchema,
    ChangePasswordStatusSchema,
    ChangePasswordVerifySchema,
)
from app.service.change_password_service import ChangePasswordError, ChangePasswordService

change_password_router = APIRouter(prefix="/auth/change-password", tags=["Auth"])


def _load_user(db: Session, current_user: User) -> User:
    """Nạp lại user trong session của request (user từ middleware thuộc session đã đóng)."""
    user = db.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài khoản.")
    return user


def _http_error(error: ChangePasswordError) -> HTTPException:
    headers = {"Retry-After": str(error.extra["retry_after"])} if "retry_after" in error.extra else None
    return HTTPException(
        status_code=error.status_code,
        detail={"code": error.code, "message": error.message, **error.extra},
        headers=headers,
    )


@change_password_router.get(
    "",
    response_model=DataResponse[ChangePasswordStatusSchema],
    summary="Trạng thái đổi mật khẩu (để mở lại đúng bước sau khi tải lại trang)",
)
def change_password_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user = _load_user(db, current_user)
    return DataResponse(data=ChangePasswordService.status(db, user))


@change_password_router.post(
    "/send-code",
    response_model=DataResponse[ChangePasswordStatusSchema],
    summary="Kiểm tra mật khẩu và gửi mã OTP qua email",
)
def send_change_password_code(
    data: ChangePasswordRequestSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = _load_user(db, current_user)
    try:
        result = ChangePasswordService.send_code(
            db, user, data.current_password, data.new_password, data.confirm_password,
        )
    except ChangePasswordError as error:
        raise _http_error(error) from None
    return DataResponse(data=result, message=f"Đã gửi mã xác nhận tới {result['email']}.")


@change_password_router.post(
    "/verify",
    response_model=DataResponse[ChangePasswordResultSchema],
    summary="Xác nhận mã OTP và đổi mật khẩu",
)
def verify_change_password_code(
    data: ChangePasswordVerifySchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = _load_user(db, current_user)
    try:
        result = ChangePasswordService.verify(db, user, data.code)
    except ChangePasswordError as error:
        raise _http_error(error) from None
    return DataResponse(data=result, message="Đổi mật khẩu thành công. Các thiết bị khác đã được đăng xuất.")


@change_password_router.post(
    "/resend",
    response_model=DataResponse[ChangePasswordStatusSchema],
    summary="Gửi lại mã OTP (mã cũ mất hiệu lực)",
)
def resend_change_password_code(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user = _load_user(db, current_user)
    try:
        result = ChangePasswordService.resend(db, user)
    except ChangePasswordError as error:
        raise _http_error(error) from None
    return DataResponse(data=result, message=f"Đã gửi lại mã xác nhận tới {result['email']}.")
