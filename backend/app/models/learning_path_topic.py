from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, UniqueConstraint, text
from sqlalchemy.orm import relationship

from app.core.database import Base


class LearningPathTopic(Base):
    """Một chủ đề (lessons) trong lộ trình.

    is_optional = False: chủ đề chính, mở khóa tuần tự theo `order`, tính vào tiến độ / lên cấp.
    is_optional = True: chủ đề mở rộng, mở bất cứ lúc nào, vẫn chấm điểm nhưng KHÔNG tính tiến độ.
    """

    __tablename__ = "learning_path_topics"
    __table_args__ = (
        UniqueConstraint("path_id", "lesson_id", name="uq_learning_path_topics_path_lesson"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    path_id = Column(Integer, ForeignKey("learning_paths.id", ondelete="CASCADE"), nullable=False)
    lesson_id = Column(
        Integer,
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order = Column(Integer, nullable=False, default=0, server_default=text("0"))
    is_optional = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=text("timezone('utc', now())"),
    )

    path = relationship("LearningPath", back_populates="topics")
    lesson = relationship("Lesson")

    def __repr__(self) -> str:
        return f"<LearningPathTopic id={self.id} path={self.path_id} lesson={self.lesson_id} order={self.order}>"
