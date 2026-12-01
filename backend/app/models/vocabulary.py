from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class Vocabulary(Base):
    """Vocabulary words belonging to a lesson."""

    __tablename__ = "vocabularies"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    lesson_id = Column(
        Integer,
        ForeignKey("lessons.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    word = Column(String(200), nullable=False)
    pronunciation = Column(String(200), nullable=True)
    image_url = Column(String(500), nullable=True)
    # Managed audio fields (replaces bare audio_url)
    # audio_status / audio_object_key: trạng thái TỔNG HỢP, giữ cho tương thích ngược.
    #   audio_status = "ready" chỉ khi cả spelling và normal đều ready;
    #   audio_object_key luôn trỏ tới file normal.
    audio_status = Column(String(20), nullable=False, default="pending")  # pending | generating | ready | failed
    audio_object_key = Column(String(500), nullable=True)
    # Hai loại audio độc lập (chỉ lưu object key MinIO, URL tạo khi trả về Frontend)
    spelling_audio_status = Column(String(20), nullable=False, default="pending", server_default="pending")
    spelling_audio_object_key = Column(String(500), nullable=True)
    normal_audio_status = Column(String(20), nullable=False, default="pending", server_default="pending")
    normal_audio_object_key = Column(String(500), nullable=True)
    audio_error = Column(Text, nullable=True)
    audio_generated_at = Column(DateTime, nullable=True)
    order = Column(Integer, nullable=True, default=0)
    # TTS provider that produced the current audio (e.g. "gtts", "mock")
    tts_provider = Column(String(50), nullable=True)
    # Approval workflow fields (mirrors Lesson approval)
    approval_status = Column(String(20), nullable=False, default="pending")  # pending | approved | rejected
    rejection_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    lesson = relationship("Lesson", back_populates="vocabulary")
    practice_details = relationship(
        "PracticeDetail",
        back_populates="vocabulary",
        cascade="all, delete-orphan",
    )
    comments = relationship("Comment", back_populates="vocabulary")

    def __repr__(self) -> str:
        return f"<Vocabulary id={self.id} word={self.word!r}>"
