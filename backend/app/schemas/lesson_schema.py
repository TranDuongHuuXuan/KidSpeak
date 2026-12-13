from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

LessonLevel = Literal["BEGINNER", "INTERMEDIATE", "ADVANCED"]
AudioStatus = Literal["pending", "generating", "ready", "failed"]
ApprovalStatus = Literal["pending", "approved", "rejected"]


class LessonCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str]
    image: Optional[str]
    order: int
    created_at: datetime
    updated_at: datetime
    # Quyền sở hữu: expert_id NULL = danh mục của Admin (Expert không thấy)
    expert_id: Optional[int] = None
    owner_name: Optional[str] = None
    is_shared: bool = True
    can_edit: bool = False  # người dùng hiện tại được sửa / xóa danh mục này


class LessonResponse(BaseModel):
    id: int
    category_id: Optional[int]
    category_name: Optional[str]
    created_by: Optional[int]
    creator_name: Optional[str]
    creator_email: Optional[str] = None
    title: str
    description: Optional[str]
    level: Optional[LessonLevel]
    order: int
    image: Optional[str]
    is_published: bool
    # Approval workflow fields – optional for backward compatibility
    is_active: Optional[bool] = None
    approval_status: Optional[ApprovalStatus] = None
    rejection_reason: Optional[str] = None
    approved_at: Optional[datetime] = None
    pending_vocabulary_count: int = 0
    created_at: datetime
    updated_at: datetime


class SyllableInfo(BaseModel):
    """Một tiếng sau khi tách: âm đầu + vần + thanh (xem app/utils/vietnamese_syllable.py)."""

    text: str
    valid: bool
    initial: Optional[str] = None  # chữ âm đầu như viết, "" nếu không có
    initial_name: Optional[str] = None  # tên đọc: "mờ", "giờ"...
    rhyme: Optional[str] = None
    rhyme_toned: Optional[str] = None
    rhyme_spoken: Optional[str] = None  # vần đọc khi đánh vần: "eo", "ọc"
    base: Optional[str] = None  # tiếng không dấu: "meo"
    tone: Optional[str] = None  # ngang/huyen/sac/hoi/nga/nang (khớp AI service)
    tone_name: Optional[str] = None
    spelling: list[str] = Field(default_factory=list)
    # Audio từng mảnh lấy từ kho âm dùng chung (spelling_clips); None khi mảnh chưa tạo xong.
    initial_audio_url: Optional[str] = None
    rhyme_audio_url: Optional[str] = None
    tone_audio_url: Optional[str] = None
    syllable_audio_url: Optional[str] = None


class SyllableAnalysisResponse(BaseModel):
    word: str
    syllables: list[SyllableInfo]
    warnings: list[str] = Field(default_factory=list)


class VocabularyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lesson_id: int
    word: str
    pronunciation: Optional[str]
    image_url: Optional[str]
    audio_status: AudioStatus
    audio_url: Optional[str]  # dynamically generated from audio_object_key; not stored
    audio_error: Optional[str]
    audio_generated_at: Optional[datetime]
    tts_provider: Optional[str] = None
    # Hai audio độc lập; URL presigned tạo khi trả về, không lưu DB
    spelling_audio_status: AudioStatus = "pending"
    spelling_audio_url: Optional[str] = None
    normal_audio_status: AudioStatus = "pending"
    normal_audio_url: Optional[str] = None
    order: int
    # Approval workflow – mirrors Lesson approval
    approval_status: Optional[ApprovalStatus] = "pending"
    rejection_reason: Optional[str] = None
    created_at: datetime
    # Tách tiếng để hướng dẫn phát âm; tính khi trả về, không lưu DB
    syllables: list[SyllableInfo] = Field(default_factory=list)


class LessonDetailResponse(BaseModel):
    """Full lesson with vocabulary list for Admin review."""

    id: int
    category_id: Optional[int]
    category_name: Optional[str]
    created_by: Optional[int]
    creator_name: Optional[str]
    creator_email: Optional[str] = None
    title: str
    description: Optional[str]
    level: Optional[LessonLevel]
    order: int
    image: Optional[str]
    is_published: bool
    is_active: bool
    approval_status: ApprovalStatus
    rejection_reason: Optional[str]
    approved_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    vocabulary: list[VocabularyResponse]


class LessonCategoryInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: Optional[str] = None
    order: int = Field(default=0, ge=0)


class LessonInput(BaseModel):
    category_id: int
    title: str = Field(min_length=1, max_length=300)
    description: Optional[str] = None
    level: LessonLevel
    order: int = Field(default=0, ge=0)
    is_published: bool = True


class AdminApproveInput(BaseModel):
    pass  # no body needed


class AdminRejectInput(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)
