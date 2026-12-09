from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Audience = Literal["ALL", "EXPERT", "STUDENT"]
AnnouncementType = Literal["system", "update", "event"]


class AnnouncementInput(BaseModel):
    """Tạo / sửa bản nháp. Độ dài được kiểm tra ở service để báo lỗi rõ ràng bằng tiếng Việt."""

    title: str = Field(..., max_length=1000)
    content: str = Field(..., max_length=20000)
    audience: Audience = "ALL"
    type: AnnouncementType = "system"


class AnnouncementItem(BaseModel):
    id: int
    title: str
    content: str
    audience: Audience
    type: AnnouncementType
    status: Literal["draft", "sent"]
    recipient_count: int = Field(description="Số người nhận ở lần gửi (0 nếu là bản nháp).")
    read_count: int = Field(description="Số người nhận đã đọc.")
    created_by_name: str | None = None
    sent_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
