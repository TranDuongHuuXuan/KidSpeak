from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

TARGET_LESSON = "LESSON"
TARGET_VOCABULARY = "VOCABULARY"
TARGET_TYPES = (TARGET_LESSON, TARGET_VOCABULARY)


class ResourceUsage(Base):
    """Gắn một học liệu vào bài học (LESSON) hoặc từ vựng (VOCABULARY).

    target_id là tham chiếu đa hình: trỏ tới lessons.id hoặc vocabularies.id tùy
    target_type, nên KHÔNG có Foreign Key trực tiếp — tầng service phải tự kiểm tra
    đối tượng tồn tại và dọn các bản ghi khi bài học / từ vựng bị xóa.
    """

    __tablename__ = "resource_usages"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('LESSON', 'VOCABULARY')",
            name="ck_resource_usages_target_type",
        ),
        # Không gắn trùng một học liệu vào cùng một đối tượng.
        # Index của constraint này (bắt đầu bằng resource_id) cũng phục vụ truy vấn theo resource_id.
        UniqueConstraint("resource_id", "target_type", "target_id", name="uq_resource_usages_resource_target"),
        # Tra cứu các học liệu đang gắn với một bài học / từ vựng.
        Index("ix_resource_usages_target", "target_type", "target_id"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    resource_id = Column(
        Integer,
        ForeignKey("learning_resources.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_type = Column(String(20), nullable=False)
    target_id = Column(Integer, nullable=False)
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=text("timezone('utc', now())"),
    )

    resource = relationship("LearningResource", back_populates="usages")

    def __repr__(self) -> str:
        return f"<ResourceUsage id={self.id} resource={self.resource_id} {self.target_type}:{self.target_id}>"
