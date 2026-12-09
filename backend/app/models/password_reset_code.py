from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.core.database import Base

PURPOSE_CHANGE = "change"   # đổi mật khẩu khi đang đăng nhập
PURPOSE_RESET = "reset"     # quên mật khẩu (khôi phục qua email)


class PasswordResetCode(Base):
    """Mã OTP gửi qua email (mỗi lần gửi một dòng), dùng cho đổi mật khẩu và quên mật khẩu.

    - purpose: "change" (đổi mật khẩu) hoặc "reset" (quên mật khẩu); hai luồng không dùng chung mã.
    - code_hash: HMAC-SHA256 của mã, không lưu mã gốc.
    - new_password_hash: (đổi mật khẩu) mật khẩu mới (bcrypt) chờ xác nhận; quên mật khẩu để NULL.
    - verified_at / reset_token_hash: (quên mật khẩu) mã đã đúng → cấp phiếu đặt lại mật khẩu dùng một lần,
      chỉ lưu HMAC của phiếu.
    - invalidated_at: mã bị thay bằng mã mới hoặc bị hủy vì nhập sai quá số lần.
      Dòng đã hủy vẫn giữ lại để đếm số lần gửi trong 1 giờ; đổi mật khẩu thành công thì xóa hết.
    """

    __tablename__ = "password_reset_codes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    purpose = Column(String(16), nullable=False, default=PURPOSE_CHANGE, server_default=PURPOSE_CHANGE)
    code_hash = Column(String(64), nullable=False)
    new_password_hash = Column(String(255), nullable=True)
    expires_at = Column(DateTime, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    invalidated_at = Column(DateTime, nullable=True)
    verified_at = Column(DateTime, nullable=True)
    reset_token_hash = Column(String(64), nullable=True, unique=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)

    def __repr__(self) -> str:
        return f"<PasswordResetCode id={self.id} user_id={self.user_id} purpose={self.purpose}>"
