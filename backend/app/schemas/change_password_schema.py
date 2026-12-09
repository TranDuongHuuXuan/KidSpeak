from pydantic import BaseModel, Field


class ChangePasswordRequestSchema(BaseModel):
    """Bước 1: kiểm tra mật khẩu và gửi mã OTP. Luật mật khẩu mới được kiểm tra ở service để báo lỗi rõ ràng."""

    current_password: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=1, max_length=200)
    confirm_password: str = Field(..., min_length=1, max_length=200)


class ChangePasswordVerifySchema(BaseModel):
    """Bước 2: mã OTP 6 chữ số nhận qua email."""

    code: str = Field(..., min_length=1, max_length=20)


class ChangePasswordStatusSchema(BaseModel):
    """Trạng thái phiên đổi mật khẩu — không bao giờ chứa mã OTP."""

    pending: bool = Field(description="Đang chờ nhập mã (có thể gửi lại mã mà không nhập lại mật khẩu).")
    code_active: bool = Field(description="Mã gần nhất còn hiệu lực.")
    expires_in: int = Field(description="Số giây còn lại trước khi mã hết hạn (0 nếu đã hết).")
    resend_after: int = Field(description="Số giây phải chờ trước khi được gửi lại mã.")
    sends_left: int = Field(description="Số lần gửi mã còn lại trong 1 giờ.")
    email: str = Field(description="Email nhận mã (đã che bớt).")
    locked: bool = Field(default=False, description="True: tài khoản không đổi được mật khẩu (vd. đăng nhập bằng Google).")
    locked_reason: str | None = Field(default=None, description="GOOGLE_ACCOUNT khi tài khoản tạo bằng Google.")


class ChangePasswordResultSchema(BaseModel):
    access_token: str = Field(description="Token mới cho phiên hiện tại; các phiên khác đã bị đăng xuất.")
