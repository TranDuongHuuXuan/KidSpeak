from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text

from app.core.database import Base


class SpellingClip(Base):
    """Một mảnh âm trong kho đánh vần dùng chung: tên âm đầu ("trờ"), vần ("ương"),
    tên thanh ("huyền") hoặc cả tiếng ("trường").

    Mỗi chữ chỉ có một file audio; mọi từ vựng chứa mảnh đó đều dùng lại file này.
    File nằm trên MinIO tại spelling-clips/{id}.wav (tên theo id để key luôn là ASCII).
    """

    __tablename__ = "spelling_clips"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    text = Column(String(50), nullable=False, unique=True, index=True)  # NFC, chữ thường
    kind = Column(String(16), nullable=False)  # initial | rhyme | tone | syllable (loại gặp đầu tiên)
    status = Column(String(20), nullable=False, default="pending")  # pending | generating | ready | failed
    object_key = Column(String(500), nullable=True)
    source = Column(String(20), nullable=False, default="tts")  # tts | recorded (ghi âm của chuyên gia)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<SpellingClip id={self.id} text={self.text!r} status={self.status}>"
