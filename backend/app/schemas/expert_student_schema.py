from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class ExpertStudentItem(BaseModel):
    """Một học viên đang được phân công cho Expert (từ bảng student_teachers)."""

    id: int
    full_name: str
    email: str
    avatar_url: Optional[str] = None
    is_active: bool
    enrolled_at: datetime
