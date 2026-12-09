from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.core.database import Base


class PasswordResetCode(Base):
    """Mã OTP xác nhận đổi mật khẩu (mỗi lần gửi một dòng).

    - code_hash: HMAC-SHA256 của mã, không lưu mã gốc.
    - new_password_hash: mật khẩu mới (bcrypt) chờ xác nhận; chỉ ghi vào users.password khi mã đúng.
    - invalidated_at: mã bị thay bằng mã mới hoặc bị hủy vì nhập sai quá số lần.
      Dòng đã hủy vẫn giữ lại để đếm số lần gửi trong 1 giờ; đổi mật khẩu thành công thì xóa hết.
    """

    __tablename__ = "password_reset_codes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    code_hash = Column(String(64), nullable=False)
    new_password_hash = Column(String(255), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    invalidated_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)

    def __repr__(self) -> str:
        return f"<PasswordResetCode id={self.id} user_id={self.user_id}>"
