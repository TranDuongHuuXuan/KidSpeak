from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

CONVERSATION_ADMIN_EXPERT = "ADMIN_EXPERT"
CONVERSATION_ADMIN_STUDENT = "ADMIN_STUDENT"
CONVERSATION_EXPERT_STUDENT = "EXPERT_STUDENT"
CONVERSATION_TYPES = (
    CONVERSATION_ADMIN_EXPERT,
    CONVERSATION_ADMIN_STUDENT,
    CONVERSATION_EXPERT_STUDENT,
)


def direct_key_for(user_a: int, user_b: int) -> str:
    """Khóa duy nhất cho hội thoại 1-1, không phụ thuộc thứ tự hai người."""
    low, high = sorted((int(user_a), int(user_b)))
    return f"{low}:{high}"


class Conversation(Base):
    """Cuộc trò chuyện 1-1 giữa hai người dùng (Admin/Expert/Student)."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(
            "conversation_type IN ('ADMIN_EXPERT', 'ADMIN_STUDENT', 'EXPERT_STUDENT')",
            name="ck_conversations_type",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    conversation_type = Column(String(20), nullable=False)
    direct_key = Column(String(50), nullable=False, unique=True)
    created_by = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    last_message_id = Column(
        Integer,
        ForeignKey(
            "messages.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_conversations_last_message_id",
        ),
        nullable=True,
    )
    last_message_at = Column(DateTime, nullable=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    creator = relationship("User", foreign_keys=[created_by])
    participants = relationship(
        "ConversationParticipant",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )
    messages = relationship(
        "Message",
        back_populates="conversation",
        foreign_keys="Message.conversation_id",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    last_message = relationship(
        "Message",
        foreign_keys=[last_message_id],
        post_update=True,
    )

    def __repr__(self) -> str:
        return f"<Conversation id={self.id} type={self.conversation_type}>"
