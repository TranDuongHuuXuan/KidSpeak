from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base

AUDIENCE_ALL = "ALL"
AUDIENCE_EXPERT = "EXPERT"
AUDIENCE_STUDENT = "STUDENT"
AUDIENCES = (AUDIENCE_ALL, AUDIENCE_EXPERT, AUDIENCE_STUDENT)

TYPES = ("system", "update", "event")

STATUS_DRAFT = "draft"
STATUS_SENT = "sent"


class Announcement(Base):
    """Bản tin Admin soạn và gửi tới một nhóm người dùng.

    Khi gửi, mỗi người nhận có một dòng notifications (announcement_id trỏ về đây) → hiện ở chuông.
    Thu hồi = xóa các dòng đó và đưa bản tin về bản nháp.
    """

    __tablename__ = "announcements"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(150), nullable=False)
    content = Column(Text, nullable=False)
    audience = Column(String(20), nullable=False, default=AUDIENCE_ALL)
    type = Column(String(20), nullable=False, default="system")
    status = Column(String(20), nullable=False, default=STATUS_DRAFT, index=True)
    recipient_count = Column(Integer, nullable=False, default=0)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    creator = relationship("User", foreign_keys=[created_by])

    def __repr__(self) -> str:
        return f"<Announcement id={self.id} status={self.status!r}>"
