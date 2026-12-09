from pydantic import BaseModel, Field

from app.schemas.user_schema import UserSchema


class ForgotPasswordSendCodeSchema(BaseModel):
    """Bước 1: email cần khôi phục."""

    email: str = Field(..., min_length=3, max_length=255)


class ForgotPasswordSendCodeResultSchema(BaseModel):
    """Mã đã được gửi — không bao giờ chứa mã OTP."""

    email: str = Field(description="Email nhận mã (đã che bớt).")
    expires_in: int = Field(description="Số giây mã còn hiệu lực.")
    resend_after: int = Field(description="Số giây phải chờ trước khi gửi lại mã.")


class ForgotPasswordVerifySchema(BaseModel):
    """Bước 2: email + mã OTP 6 chữ số."""

    email: str = Field(..., min_length=3, max_length=255)
    code: str = Field(..., min_length=1, max_length=20)


class ForgotPasswordVerifyResultSchema(BaseModel):
    reset_token: str = Field(description="Phiếu đặt lại mật khẩu, dùng một lần.")
    expires_in: int = Field(description="Số giây phiếu còn hiệu lực.")


class ForgotPasswordResetSchema(BaseModel):
    """Bước 3: đặt mật khẩu mới. Luật mật khẩu được kiểm tra ở service để báo lỗi rõ ràng."""

    reset_token: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=1, max_length=200)
    confirm_password: str = Field(..., min_length=1, max_length=200)


class ForgotPasswordResetResultSchema(BaseModel):
    """access_token = None khi chưa đăng nhập được ngay (vd. hệ thống đang bảo trì)."""

    access_token: str | None = None
    user_principal: UserSchema | None = None
    notice_code: str | None = Field(default=None, description="SYSTEM_MAINTENANCE khi chưa thể đăng nhập.")
    notice: str | None = None
