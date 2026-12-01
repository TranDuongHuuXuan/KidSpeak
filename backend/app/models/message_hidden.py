from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer

from app.core.database import Base


class MessageHidden(Base):
    """Tin nhắn bị một người dùng "xóa ở phía tôi" (không ảnh hưởng người khác)."""

    __tablename__ = "message_hidden"

    message_id = Column(
        Integer,
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<MessageHidden message={self.message_id} user={self.user_id}>"
