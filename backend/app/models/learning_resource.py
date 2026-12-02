from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

RESOURCE_TYPES = ("document", "spreadsheet", "image", "video", "audio", "archive")
# Chỉ các loại này phải qua Admin duyệt trước khi dùng cho chủ đề / từ vựng.
REVIEW_TYPES = frozenset({"image", "audio", "video"})

STATUS_NOT_REQUIRED = "not_required"  # tài liệu, bảng tính, tệp nén: không cần duyệt
STATUS_UNASSIGNED = "unassigned"      # chưa gắn với chủ đề/từ vựng
STATUS_DRAFT = "draft"                # đã gắn nhưng vừa cập nhật, chờ bấm "Gửi duyệt"
STATUS_PENDING = "pending"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"
APPROVAL_STATUSES = (
    STATUS_NOT_REQUIRED,
    STATUS_UNASSIGNED,
    STATUS_DRAFT,
    STATUS_PENDING,
    STATUS_APPROVED,
    STATUS_REJECTED,
)

TARGET_CATEGORY = "category"
TARGET_VOCABULARY = "vocabulary"


def _in_list(column: str, values) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class LearningResource(Base):
    """Học liệu (file) trong "Kho học liệu". File thật nằm ở MinIO; bảng này chỉ lưu metadata."""

    __tablename__ = "learning_resources"
    __table_args__ = (
        CheckConstraint(_in_list("resource_type", RESOURCE_TYPES), name="ck_learning_resources_type"),
        CheckConstraint(_in_list("approval_status", APPROVAL_STATUSES), name="ck_learning_resources_status"),
        CheckConstraint(
            "target_type IS NULL OR target_type IN ('category', 'vocabulary')",
            name="ck_learning_resources_target_type",
        ),
        Index("ix_learning_resources_type_status", "resource_type", "approval_status"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    resource_type = Column(String(20), nullable=False)
    original_filename = Column(String(255), nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size = Column(BigInteger, nullable=False)
    # Đường dẫn trong MinIO (do server sinh, không dùng tên file của client).
    object_key = Column(String(500), nullable=False, unique=True)
    thumbnail_key = Column(String(500), nullable=True)

    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # ── Gắn với chủ đề / từ vựng và luồng duyệt (chỉ ảnh, âm thanh, video) ──────
    approval_status = Column(String(20), nullable=False, default=STATUS_NOT_REQUIRED)
    target_type = Column(String(20), nullable=True)
    target_category_id = Column(Integer, ForeignKey("lesson_categories.id", ondelete="SET NULL"), nullable=True, index=True)
    target_vocabulary_id = Column(Integer, ForeignKey("vocabularies.id", ondelete="SET NULL"), nullable=True, index=True)
    submitted_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    submitted_at = Column(DateTime, nullable=True)
    reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    rejection_reason = Column(Text, nullable=True)

    creator = relationship("User", foreign_keys=[created_by])
    submitter = relationship("User", foreign_keys=[submitted_by])
    reviewer = relationship("User", foreign_keys=[reviewed_by])
    target_category = relationship("LessonCategory", foreign_keys=[target_category_id])
    target_vocabulary = relationship("Vocabulary", foreign_keys=[target_vocabulary_id])

    def __repr__(self) -> str:
        return f"<LearningResource id={self.id} type={self.resource_type} status={self.approval_status}>"
