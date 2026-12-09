from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.database import Base


class SystemSetting(Base):
    """Cấu hình hệ thống dạng key → JSON (Admin › Cấu hình hệ thống / Phân quyền chức năng).

    Giai đoạn 1 dùng một dòng key="system_config":
        {"maintenance": {"enabled", "message", "until"}, "features": {feature_key: {"state", "message"}}}
    """

    __tablename__ = "system_settings"

    key = Column(String(64), primary_key=True)
    value = Column(JSON, nullable=False, default=dict)
    updated_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    updater = relationship("User", foreign_keys=[updated_by])

    def __repr__(self) -> str:
        return f"<SystemSetting key={self.key!r}>"
