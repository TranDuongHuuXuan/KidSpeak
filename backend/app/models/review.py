from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base


class Review(Base):
    """Đánh giá 1–5 sao kèm nhận xét của một người dùng.

    Một dòng đánh giá đúng MỘT đối tượng:
      - lesson_id: đánh giá bài học (thiết kế ban đầu của bảng);
      - expert_id: học viên đánh giá giảng viên (mỗi học viên một đánh giá / giảng viên, sửa được).
    Admin có thể ẩn đánh giá không phù hợp (is_hidden): ẩn khỏi danh sách công khai và điểm trung bình.
    """

    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating_range"),
        CheckConstraint(
            "(lesson_id IS NOT NULL AND expert_id IS NULL) OR (lesson_id IS NULL AND expert_id IS NOT NULL)",
            name="ck_reviews_single_target",
        ),
        # NULL không trùng nhau → chỉ ràng buộc các dòng đánh giá giảng viên.
        UniqueConstraint("user_id", "expert_id", name="uq_reviews_user_expert"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lesson_id = Column(
        Integer,
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    expert_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    rating = Column(Integer, nullable=False)
    comment = Column(Text, nullable=True)
    is_hidden = Column(Boolean, nullable=False, default=False, server_default="false")
    hidden_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="reviews", foreign_keys=[user_id])
    lesson = relationship("Lesson", back_populates="reviews")
    expert = relationship("User", foreign_keys=[expert_id])

    def __repr__(self) -> str:
        target = f"lesson={self.lesson_id}" if self.lesson_id else f"expert={self.expert_id}"
        return f"<Review id={self.id} {target} rating={self.rating}>"
