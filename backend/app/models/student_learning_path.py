from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

SLP_NOT_STARTED = "NOT_STARTED"
SLP_IN_PROGRESS = "IN_PROGRESS"
SLP_COMPLETED = "COMPLETED"
SLP_SKIPPED = "SKIPPED"
SLP_ARCHIVED = "ARCHIVED"
SLP_STATUSES = (SLP_NOT_STARTED, SLP_IN_PROGRESS, SLP_COMPLETED, SLP_SKIPPED, SLP_ARCHIVED)


class StudentLearningPath(Base):
    """Học sinh được gán vào một lộ trình + tiến độ trên lộ trình đó.

    expert_id lặp lại learning_paths.expert_id để nhóm / lọc lộ trình của học sinh theo từng Expert
    mà không cần join.
    """

    __tablename__ = "student_learning_paths"
    __table_args__ = (
        CheckConstraint(
            "status IN ('NOT_STARTED', 'IN_PROGRESS', 'COMPLETED', 'SKIPPED', 'ARCHIVED')",
            name="ck_student_learning_paths_status",
        ),
        CheckConstraint("progress >= 0 AND progress <= 100", name="ck_student_learning_paths_progress"),
        UniqueConstraint("student_id", "path_id", name="uq_student_learning_paths_student_path"),
        Index("ix_student_learning_paths_student_expert", "student_id", "expert_id"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    path_id = Column(
        Integer,
        ForeignKey("learning_paths.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    expert_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = Column(String(20), nullable=False, default=SLP_NOT_STARTED, server_default=SLP_NOT_STARTED)
    # Phần trăm hoàn thành (0–100), chỉ tính các chủ đề chính.
    progress = Column(Float, nullable=False, default=0.0, server_default=text("0"))
    current_topic_id = Column(
        Integer,
        ForeignKey("learning_path_topics.id", ondelete="SET NULL"),
        nullable=True,
    )
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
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

    student = relationship("User", foreign_keys=[student_id])
    expert = relationship("User", foreign_keys=[expert_id])
    path = relationship("LearningPath", back_populates="enrollments")
    current_topic = relationship("LearningPathTopic", foreign_keys=[current_topic_id])

    def __repr__(self) -> str:
        return (
            f"<StudentLearningPath id={self.id} student={self.student_id} "
            f"path={self.path_id} {self.status} {self.progress}%>"
        )
