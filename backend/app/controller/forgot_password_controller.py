"""Quên mật khẩu — không cần đăng nhập.

POST /auth/forgot-password/send-code  {email}                          kiểm tra email, gửi mã OTP
POST /auth/forgot-password/verify     {email, code}                    mã đúng → phiếu đặt lại mật khẩu (10 phút)
POST /auth/forgot-password/reset      {reset_token, new_password, ...} đổi mật khẩu → token đăng nhập

Lỗi nghiệp vụ trả 400/403/404/429/503 dạng {success: false, code, message, ...}.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.logger import logger
from app.schemas.base_schema import DataResponse
from app.schemas.forgot_password_schema import (
    ForgotPasswordResetResultSchema,
    ForgotPasswordResetSchema,
    ForgotPasswordSendCodeResultSchema,
    ForgotPasswordSendCodeSchema,
    ForgotPasswordVerifyResultSchema,
    ForgotPasswordVerifySchema,
)
from app.schemas.user_schema import UserSchema
from app.service.forgot_password_service import ForgotPasswordError, forgot_password_service

forgot_password_router = APIRouter(prefix="/auth/forgot-password", tags=["Auth"])


def _client_key(request: Request) -> str:
    return request.client.host if request.client else ""


def _error_response(error: ForgotPasswordError) -> JSONResponse:
    headers = {"Retry-After": str(error.extra["retry_after"])} if "retry_after" in error.extra else None
    return JSONResponse(
        status_code=error.status_code,
        content={"success": False, "code": error.code, "message": error.message, **error.extra},
        headers=headers,
    )


def _unexpected(db: Session, action: str) -> HTTPException:
    db.rollback()
    logger.error("Unexpected error while %s.", action)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Không thể khôi phục mật khẩu lúc này. Vui lòng thử lại sau.",
    )


@forgot_password_router.post(
    "/send-code",
    response_model=DataResponse[ForgotPasswordSendCodeResultSchema],
    summary="Gửi mã OTP khôi phục mật khẩu qua email",
)
def send_forgot_password_code(data: ForgotPasswordSendCodeSchema, request: Request, db: Session = Depends(get_db)):
    try:
        result = forgot_password_service.send_code(db, data.email, _client_key(request))
    except ForgotPasswordError as error:
        return _error_response(error)
    except Exception:
        raise _unexpected(db, "sending a forgot-password code") from None
    return DataResponse(
        data=result,
        message=f"Đã gửi mã xác nhận tới {result['email']}.",
    )


@forgot_password_router.post(
    "/verify",
    response_model=DataResponse[ForgotPasswordVerifyResultSchema],
    summary="Xác nhận mã OTP, nhận phiếu đặt lại mật khẩu",
)
def verify_forgot_password_code(data: ForgotPasswordVerifySchema, request: Request, db: Session = Depends(get_db)):
    try:
        result = forgot_password_service.verify(db, data.email, data.code, _client_key(request))
    except ForgotPasswordError as error:
        return _error_response(error)
    except Exception:
        raise _unexpected(db, "verifying a forgot-password code") from None
    return DataResponse(data=result, message="Mã xác nhận chính xác. Hãy đặt mật khẩu mới.")


@forgot_password_router.post(
    "/reset",
    response_model=DataResponse[ForgotPasswordResetResultSchema],
    summary="Đặt mật khẩu mới và đăng nhập",
)
def reset_forgotten_password(data: ForgotPasswordResetSchema, db: Session = Depends(get_db)):
    try:
        result = forgot_password_service.reset(db, data.reset_token, data.new_password, data.confirm_password)
    except ForgotPasswordError as error:
        return _error_response(error)
    except Exception:
        raise _unexpected(db, "resetting a forgotten password") from None

    blocked = result["blocked"]
    user_principal = None
    if result["access_token"]:
        user_principal = UserSchema.model_validate(result["user"]).model_copy(update={"role_name": result["role_name"]})
    return DataResponse(
        data=ForgotPasswordResetResultSchema(
            access_token=result["access_token"],
            user_principal=user_principal,
            notice_code=blocked["code"] if blocked else None,
            notice=blocked["message"] if blocked else None,
        ),
        message="Đặt lại mật khẩu thành công.",
    )
