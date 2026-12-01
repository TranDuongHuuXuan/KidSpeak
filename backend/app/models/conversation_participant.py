from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class ConversationParticipant(Base):
    """Thành viên của một cuộc trò chuyện.

    Read receipt dùng watermark: mọi tin có id <= last_read_message_id
    (do người khác gửi) được xem là đã đọc. Cách này mở rộng được cho
    hội thoại nhiều người mà không cần một dòng cho mỗi cặp tin nhắn/người.
    """

    __tablename__ = "conversation_participants"
    __table_args__ = (
        UniqueConstraint("conversation_id", "user_id", name="uq_conversation_participant"),
        Index("ix_conversation_participants_user_active", "user_id", "is_active"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    joined_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_read_message_id = Column(Integer, nullable=True)
    last_read_at = Column(DateTime, nullable=True)
    last_delivered_message_id = Column(Integer, nullable=True)
    is_muted = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)

    conversation = relationship("Conversation", back_populates="participants")
    user = relationship("User")

    def __repr__(self) -> str:
        return (
            f"<ConversationParticipant conversation={self.conversation_id} "
            f"user={self.user_id}>"
        )
