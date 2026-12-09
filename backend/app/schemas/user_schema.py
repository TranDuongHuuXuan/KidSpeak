from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


# ── User response schema ──────────────────────────────────────────────────────
class UserSchema(BaseModel):
    """Response schema for user information — mapped from the User model."""

    id: int
    full_name: str
    email: str
    role_id: Optional[int] = None
    role_name: Optional[str] = None
    date_of_birth: Optional[datetime] = None
    avatar: Optional[str] = None
    specialty: Optional[str] = None
    bio: Optional[str] = None
    is_active: bool
    # LOCAL (email + mật khẩu) | GOOGLE (đăng nhập bằng Google, không có mật khẩu)
    auth_provider: str = "LOCAL"
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UserProfileUpdateSchema(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    date_of_birth: date | None = None
    # Chỉ giảng viên (EXPERT) được cập nhật hai trường này; chuỗi rỗng = xóa.
    specialty: str | None = Field(default=None, max_length=150)
    bio: str | None = Field(default=None, max_length=1000)

    model_config = ConfigDict(extra="forbid")


# ── Minimal register response schema ─────────────────────────────────────────
class UserRegisterResponseSchema(BaseModel):
    """Slim response schema returned after registration — no sensitive fields."""

    id: int
    full_name: str
    email: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


# ── Login response schema ─────────────────────────────────────────────────────
class LoginResponseSchema(BaseModel):
    """Response schema returned after a successful login."""

    access_token: str
    token_type: str = "bearer"
    user: UserSchema

    model_config = {"from_attributes": True}
