from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base

TOPIC_NOT_STARTED = "NOT_STARTED"
TOPIC_IN_PROGRESS = "IN_PROGRESS"
TOPIC_COMPLETED = "COMPLETED"
TOPIC_STATUSES = (TOPIC_NOT_STARTED, TOPIC_IN_PROGRESS, TOPIC_COMPLETED)


class StudentTopicProgress(Base):
    """Tiến độ của học sinh trên một chủ đề (lesson_categories).

    Gắn theo chủ đề chứ không theo lộ trình, nên một chủ đề nằm ở nhiều lộ trình chỉ học một lần.
    completed_words: số từ có điểm cao nhất ≥ WORD_COMPLETED_MIN_SCORE.
    """

    __tablename__ = "student_topic_progress"
    __table_args__ = (
        CheckConstraint(
            "status IN ('NOT_STARTED', 'IN_PROGRESS', 'COMPLETED')",
            name="ck_student_topic_progress_status",
        ),
        CheckConstraint(
            "completed_words >= 0 AND total_words >= 0 AND completed_words <= total_words",
            name="ck_student_topic_progress_words",
        ),
        UniqueConstraint("student_id", "category_id", name="uq_student_topic_progress_student_category"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category_id = Column(
        Integer,
        ForeignKey("lesson_categories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    completed_words = Column(Integer, nullable=False, default=0, server_default=text("0"))
    total_words = Column(Integer, nullable=False, default=0, server_default=text("0"))
    avg_score = Column(Float, nullable=True)
    status = Column(String(20), nullable=False, default=TOPIC_NOT_STARTED, server_default=TOPIC_NOT_STARTED)
    completed_at = Column(DateTime, nullable=True)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        server_default=text("timezone('utc', now())"),
    )

    student = relationship("User", foreign_keys=[student_id])
    category = relationship("LessonCategory")

    def __repr__(self) -> str:
        return (
            f"<StudentTopicProgress student={self.student_id} category={self.category_id} "
            f"{self.completed_words}/{self.total_words} {self.status}>"
        )
