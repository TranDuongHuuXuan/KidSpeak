from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class LearningResource(Base):
    """Học liệu do Expert tải lên. File thật nằm ở MinIO; bảng chỉ lưu metadata + object_key."""

    __tablename__ = "learning_resources"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    expert_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(255), nullable=False)
    # Loại học liệu, ví dụ: PDF, DOCX, XLSX, IMAGE, AUDIO, VIDEO, ZIP.
    resource_type = Column(String(20), nullable=False, index=True)
    # Đường dẫn object trong MinIO (không lưu URL trực tiếp).
    object_key = Column(String(500), nullable=False, unique=True)
    mime_type = Column(String(100), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=text("timezone('utc', now())"),
    )
    reject_status = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    reject_reason = Column(Text, nullable=True)

    expert = relationship("User", back_populates="learning_resources")
    usages = relationship(
        "ResourceUsage",
        back_populates="resource",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<LearningResource id={self.id} type={self.resource_type} expert={self.expert_id}>"
