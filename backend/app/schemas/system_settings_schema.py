from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

FeatureState = Literal["active", "maintenance", "off"]


class MaintenanceUpdate(BaseModel):
    enabled: Optional[bool] = None
    message: Optional[str] = Field(None, max_length=500)
    until: Optional[datetime] = None


class FeatureUpdate(BaseModel):
    state: Optional[FeatureState] = None
    message: Optional[str] = Field(None, max_length=300)


class AccountUpdate(BaseModel):
    allow_registration: Optional[bool] = None
    allow_teacher_requests: Optional[bool] = None


class SecurityUpdate(BaseModel):
    password_min_length: Optional[int] = None
    session_minutes: Optional[int] = None


class BannerUpdate(BaseModel):
    enabled: Optional[bool] = None
    message: Optional[str] = Field(None, max_length=300)
    tone: Optional[Literal["info", "warning", "success"]] = None
    audience: Optional[Literal["ALL", "STUDENT", "EXPERT"]] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    dismissible: Optional[bool] = None


class GuestLearningUpdate(BaseModel):
    lesson_ids: Optional[list[int]] = Field(None, max_length=50)
    words_per_topic: Optional[int] = None
    daily_scores: Optional[int] = None


class SystemSettingsUpdate(BaseModel):
    maintenance: Optional[MaintenanceUpdate] = None
    account: Optional[AccountUpdate] = None
    security: Optional[SecurityUpdate] = None
    banner: Optional[BannerUpdate] = None
    guest_learning: Optional[GuestLearningUpdate] = None
    features: Optional[dict[str, FeatureUpdate]] = None
