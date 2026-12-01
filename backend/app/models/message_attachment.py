from datetime import datetime

from sqlalchemy import CheckConstraint, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.database import Base


class MessageAttachment(Base):
    """Metadata file đính kèm; nội dung binary lưu ở MinIO (object_key)."""

    __tablename__ = "message_attachments"
    __table_args__ = (
        CheckConstraint(
            "file_type IN ('image', 'audio', 'file')",
            name="ck_message_attachments_file_type",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    message_id = Column(
        Integer,
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Tên gốc chỉ dùng để hiển thị/tải xuống; không dùng để sinh object_key.
    file_name = Column(String(255), nullable=False)
    object_key = Column(String(500), nullable=False, unique=True)
    file_type = Column(String(10), nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size = Column(Integer, nullable=False)
    duration = Column(Float, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    message = relationship("Message", back_populates="attachments")

    def __repr__(self) -> str:
        return f"<MessageAttachment id={self.id} message={self.message_id}>"
