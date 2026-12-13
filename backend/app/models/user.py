from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class User(Base):
    """User table shared by administrators, teachers, and students."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)
    # NULL với tài khoản tạo bằng Google (không có mật khẩu, không đổi / tạo mật khẩu được).
    password = Column(String(255), nullable=True)
    # "sub" của Google — định danh cố định của tài khoản Google (email Google có thể đổi).
    google_id = Column(String(64), nullable=True, unique=True, index=True)
    role_id = Column(
        Integer,
        ForeignKey("roles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    date_of_birth = Column(DateTime, nullable=True)
    avatar = Column(String(500), nullable=True)
    # Hồ sơ giảng viên (chỉ EXPERT cập nhật) — hiển thị ở màn "Đăng ký giáo viên học tập" của học viên.
    specialty = Column(String(150), nullable=True)
    bio = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    # Thời điểm đổi mật khẩu gần nhất (UTC): token phát hành trước mốc này bị từ chối → đăng xuất phiên khác.
    password_changed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    role = relationship("Role", back_populates="users")

    @property
    def auth_provider(self) -> str:
        """GOOGLE: tài khoản tạo bằng Google; LOCAL: email + mật khẩu."""
        return "GOOGLE" if self.google_id else "LOCAL"
    notifications = relationship(
        "Notification",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    teacher_classes = relationship(
        "StudentTeacher",
        foreign_keys="StudentTeacher.teacher_id",
        back_populates="teacher",
        cascade="all, delete-orphan",
    )
    student_classes = relationship(
        "StudentTeacher",
        foreign_keys="StudentTeacher.student_id",
        back_populates="student",
        cascade="all, delete-orphan",
    )
    suggestions_created = relationship(
        "PracticeSuggestion",
        foreign_keys="PracticeSuggestion.teacher_id",
        back_populates="teacher",
        cascade="all, delete-orphan",
    )
    suggestions_received = relationship(
        "PracticeSuggestion",
        foreign_keys="PracticeSuggestion.student_id",
        back_populates="student",
        cascade="all, delete-orphan",
    )
    lessons = relationship(
        "Lesson",
        foreign_keys="Lesson.creator_id",
        back_populates="creator",
        cascade="all, delete-orphan",
    )
    practice_sessions = relationship(
        "PracticeSession",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    course_enrollments = relationship(
        "CourseEnrollment",
        back_populates="student",
        cascade="all, delete-orphan",
    )
    classes_taught = relationship(
        "Classroom",
        back_populates="teacher",
        cascade="all, delete-orphan",
    )
    comments = relationship(
        "Comment",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    reviews = relationship(
        "Review",
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="Review.user_id",
    )
    activity_logs = relationship(
        "ActivityLog",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    practice_histories = relationship(
        "PracticeHistory",
        back_populates="student",
        cascade="all, delete-orphan",
    )
    learning_resources = relationship(
        "LearningResource",
        back_populates="expert",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email!r}>"
