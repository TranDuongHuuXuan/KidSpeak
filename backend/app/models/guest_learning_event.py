from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.core.database import Base

EVENT_SCORE = "score"    # khách được AI chấm một lượt
EVENT_IMPORT = "import"  # học sinh lưu kết quả học thử vào tài khoản (khách → học sinh)


class GuestLearningEvent(Base):
    """Sự kiện học thử để thống kê (Admin › Học thử). Không lưu bản ghi âm hay thông tin cá nhân.

    guest_key: mã ngẫu nhiên trình duyệt tự tạo ("g:<uuid>"), hoặc băm IP ("ip:<hash>") khi không có —
    dùng để đếm số khách và tỉ lệ khách học thử rồi đăng ký.
    """

    __tablename__ = "guest_learning_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event = Column(String(16), nullable=False)
    guest_key = Column(String(80), nullable=False, index=True)
    lesson_id = Column(Integer, ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True)
    vocabulary_id = Column(Integer, ForeignKey("vocabularies.id", ondelete="SET NULL"), nullable=True)
    score = Column(Integer, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)

    def __repr__(self) -> str:
        return f"<GuestLearningEvent id={self.id} event={self.event}>"
