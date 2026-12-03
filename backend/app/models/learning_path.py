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
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

PATH_TYPE_STANDARD = "STANDARD"   # lộ trình chuẩn, dùng chung cho mọi học sinh của Expert
PATH_TYPE_PERSONAL = "PERSONAL"   # lộ trình cá nhân, Expert tạo riêng cho một học sinh
PATH_TYPES = (PATH_TYPE_STANDARD, PATH_TYPE_PERSONAL)

LEVEL_BASIC = "BASIC"
LEVEL_INTERMEDIATE = "INTERMEDIATE"
LEVEL_ADVANCED = "ADVANCED"
LEVELS = (LEVEL_BASIC, LEVEL_INTERMEDIATE, LEVEL_ADVANCED)  # theo thứ tự tăng dần

PATH_DRAFT = "DRAFT"
PATH_ACTIVE = "ACTIVE"
PATH_ARCHIVED = "ARCHIVED"
PATH_STATUSES = (PATH_DRAFT, PATH_ACTIVE, PATH_ARCHIVED)

# Tối đa số lộ trình cá nhân chưa lưu trữ cho mỗi cặp (expert, student) — kiểm tra ở tầng service.
MAX_ACTIVE_PERSONAL_PATHS = 3


class LearningPath(Base):
    """Lộ trình học tập của một Expert.

    - STANDARD: student_id NULL, level bắt buộc; mỗi Expert có tối đa 1 lộ trình chuẩn / level
      (partial unique index uq_learning_paths_standard_level).
    - PERSONAL: student_id bắt buộc; level tùy chọn.
    """

    __tablename__ = "learning_paths"
    __table_args__ = (
        CheckConstraint("path_type IN ('STANDARD', 'PERSONAL')", name="ck_learning_paths_path_type"),
        CheckConstraint(
            "level IS NULL OR level IN ('BASIC', 'INTERMEDIATE', 'ADVANCED')",
            name="ck_learning_paths_level",
        ),
        CheckConstraint("status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')", name="ck_learning_paths_status"),
        CheckConstraint(
            "(path_type = 'STANDARD' AND student_id IS NULL AND level IS NOT NULL) "
            "OR (path_type = 'PERSONAL' AND student_id IS NOT NULL)",
            name="ck_learning_paths_type_fields",
        ),
        CheckConstraint("duration IS NULL OR duration > 0", name="ck_learning_paths_duration"),
        Index(
            "uq_learning_paths_standard_level",
            "expert_id",
            "level",
            unique=True,
            postgresql_where=text("path_type = 'STANDARD'"),
            sqlite_where=text("path_type = 'STANDARD'"),
        ),
        Index("ix_learning_paths_expert_student", "expert_id", "student_id"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    expert_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    path_type = Column(String(20), nullable=False)
    level = Column(String(20), nullable=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    goal = Column(Text, nullable=True)
    # Thời lượng dự kiến, tính theo tuần.
    duration = Column(Integer, nullable=True)
    status = Column(String(20), nullable=False, default=PATH_DRAFT, server_default=PATH_DRAFT)
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=text("timezone('utc', now())"),
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        server_default=text("timezone('utc', now())"),
    )

    expert = relationship("User", foreign_keys=[expert_id])
    student = relationship("User", foreign_keys=[student_id])
    topics = relationship(
        "LearningPathTopic",
        back_populates="path",
        cascade="all, delete-orphan",
        order_by="LearningPathTopic.order",
    )
    enrollments = relationship(
        "StudentLearningPath",
        back_populates="path",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<LearningPath id={self.id} {self.path_type}/{self.level} expert={self.expert_id}>"
