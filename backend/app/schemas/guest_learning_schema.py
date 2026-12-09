from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.pronunciation_schema import ScoreComponent, SyllableResult


class GuestQuota(BaseModel):
    limit: int = Field(description="Số lượt chấm thử mỗi 24 giờ.")
    remaining: int = Field(description="Số lượt chấm thử còn lại.")


class GuestTopic(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    level: Optional[str] = None
    category_name: Optional[str] = None
    image: Optional[str] = None
    word_count: int
    free: bool = Field(description="Chủ đề mở cho khách học thử.")
    free_word_count: int


class GuestTopicList(BaseModel):
    topics: list[GuestTopic]
    quota: GuestQuota


class GuestWord(BaseModel):
    id: int
    word: str
    pronunciation: Optional[str] = None
    image_url: Optional[str] = None
    normal_audio_url: Optional[str] = None
    spelling_audio_url: Optional[str] = None
    syllables: list[dict] = []


class GuestTopicDetail(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    level: Optional[str] = None
    category_name: Optional[str] = None
    image: Optional[str] = None
    words: list[GuestWord]
    locked_word_count: int = Field(description="Số từ còn lại chỉ học sinh mới luyện được.")
    quota: GuestQuota


class GuestScoreResult(BaseModel):
    vocabulary_id: int
    word: str
    overall: int
    label: str
    classification: str
    components: list[ScoreComponent]
    transcription: str
    confidence: float
    syllables: list[SyllableResult]
    strengths: str
    improvement: str
    retry_guide: str
    suggestion: str
    receipt: str = Field(description="Biên nhận đã ký để lưu điểm vào tài khoản khi đăng ký.")
    quota: GuestQuota


class GuestProgressImportSchema(BaseModel):
    receipts: list[str] = Field(default_factory=list, max_length=200)
    guest_id: Optional[str] = Field(None, max_length=64, description="Mã khách ngẫu nhiên của trình duyệt (thống kê).")


class GuestProgressImportResult(BaseModel):
    imported: int
    words: list[str]


class GuestAdminLesson(BaseModel):
    id: int
    title: str
    category_name: Optional[str] = None
    level: Optional[str] = None
    word_count: int


class GuestDailyStat(BaseModel):
    date: str
    scores: int
    guests: int
    signups: int


class GuestTopTopic(BaseModel):
    lesson_id: int
    title: str
    scores: int
    guests: int
    average_score: float


class GuestLearningStats(BaseModel):
    days: int
    scores: int = Field(description="Số lượt chấm của khách.")
    guests: int = Field(description="Số khách đã học thử (theo mã trình duyệt).")
    converted: int = Field(description="Số khách học thử rồi lưu kết quả vào tài khoản học sinh.")
    imports: int
    conversion_rate: float = Field(description="converted / guests (%).")
    average_score: Optional[float] = None
    daily: list[GuestDailyStat]
    top_topics: list[GuestTopTopic]
