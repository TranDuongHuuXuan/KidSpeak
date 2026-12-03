from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.orm import relationship

from app.core.database import Base


class LessonCategory(Base):
    """Lesson category or topic table.

    expert_id NULL = danh mục của Admin (Expert không thấy); khác NULL = danh mục
    riêng của Expert đó. Không có danh mục dùng chung giữa các Expert. Quy tắc quyền: app/service/ownership.py.
    """

    __tablename__ = "lesson_categories"
    __table_args__ = (
        # Tên duy nhất trong phạm vi chủ sở hữu (không phân biệt hoa thường):
        # giữa các danh mục của Admin, và giữa các danh mục của cùng một Expert.
        Index(
            "uq_lesson_categories_shared_name",
            func.lower(text("name")),
            unique=True,
            postgresql_where=text("expert_id IS NULL"),
            sqlite_where=text("expert_id IS NULL"),
        ),
        Index(
            "uq_lesson_categories_expert_name",
            "expert_id",
            func.lower(text("name")),
            unique=True,
            postgresql_where=text("expert_id IS NOT NULL"),
            sqlite_where=text("expert_id IS NOT NULL"),
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    expert_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    image = Column(String(500), nullable=True)
    order = Column(Integer, nullable=True, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    expert = relationship("User", foreign_keys=[expert_id])
    lessons = relationship(
        "Lesson",
        back_populates="category",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<LessonCategory id={self.id} name={self.name!r} expert={self.expert_id}>"
