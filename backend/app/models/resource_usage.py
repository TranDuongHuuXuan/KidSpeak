from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

TARGET_CATEGORY = "CATEGORY"      # chủ đề (lesson_categories)
TARGET_LESSON = "LESSON"
TARGET_VOCABULARY = "VOCABULARY"
TARGET_TYPES = (TARGET_CATEGORY, TARGET_LESSON, TARGET_VOCABULARY)

USAGE_PENDING = "PENDING"
USAGE_APPROVED = "APPROVED"
USAGE_REJECTED = "REJECTED"
USAGE_STATUSES = (USAGE_PENDING, USAGE_APPROVED, USAGE_REJECTED)


class ResourceUsage(Base):
    """Một lần Expert đính kèm học liệu vào chủ đề (CATEGORY), bài học (LESSON) hoặc từ vựng (VOCABULARY).

    Mỗi bản ghi cũng là một yêu cầu duyệt: PENDING → APPROVED | REJECTED (kèm lý do).

    target_id là tham chiếu đa hình: trỏ tới lesson_categories.id, lessons.id hoặc
    vocabularies.id tùy target_type, nên KHÔNG có Foreign Key trực tiếp — tầng service
    phải tự kiểm tra đối tượng tồn tại và dọn các bản ghi khi đối tượng bị xóa.
    """

    __tablename__ = "resource_usages"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('CATEGORY', 'LESSON', 'VOCABULARY')",
            name="ck_resource_usages_target_type",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED')",
            name="ck_resource_usages_status",
        ),
        # Không gắn trùng một học liệu vào cùng một đối tượng.
        # Index của constraint này (bắt đầu bằng resource_id) cũng phục vụ truy vấn theo resource_id.
        UniqueConstraint("resource_id", "target_type", "target_id", name="uq_resource_usages_resource_target"),
        # Tra cứu các học liệu đang gắn với một chủ đề / bài học / từ vựng.
        Index("ix_resource_usages_target", "target_type", "target_id"),
        # Danh sách duyệt của Admin: lọc theo trạng thái, mới gửi trước.
        Index("ix_resource_usages_status_submitted", "status", "submitted_at"),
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

    # ── Luồng duyệt ──────────────────────────────────────────────────────────
    status = Column(String(20), nullable=False, default=USAGE_PENDING, server_default=USAGE_PENDING)
    # Thời điểm gửi duyệt gần nhất (đổi khi Expert gửi duyệt lại sau khi bị từ chối).
    submitted_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=text("timezone('utc', now())"),
    )
    reject_reason = Column(Text, nullable=True)
    reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    resource = relationship("LearningResource", back_populates="usages")
    reviewer = relationship("User", foreign_keys=[reviewed_by])

    def __repr__(self) -> str:
        return f"<ResourceUsage id={self.id} resource={self.resource_id} {self.target_type}:{self.target_id} {self.status}>"
