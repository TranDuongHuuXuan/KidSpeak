"""Schema cho trang Chủ đề / Chi tiết chủ đề / Kết quả học tập của học viên."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.lesson_schema import LessonResponse, VocabularyResponse

TopicStatus = Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"]


class StudentLessonProgress(BaseModel):
    lesson_id: int
    word_count: int  # số từ đã duyệt của bài
    practiced_words: int  # số từ đã luyện ít nhất một lần
    completed_words: int  # số từ có điểm cao nhất ≥ WORD_COMPLETED_MIN_SCORE
    progress: int  # 0..100 = completed_words / word_count
    avg_score: Optional[float]  # TB điểm cao nhất của các từ đã luyện
    status: TopicStatus
    attempts: int
    last_practiced_at: Optional[str]
    completed_at: Optional[str]


class StudentVocabulary(VocabularyResponse):
    attempts: int
    best_score: Optional[float]
    last_score: Optional[float]
    last_practiced_at: Optional[str]
    completed: bool


class StudentLessonDetail(LessonResponse):
    progress: StudentLessonProgress
    vocabularies: list[StudentVocabulary]


class PracticeAttempt(BaseModel):
    id: int
    lesson_id: int
    lesson_title: str
    lesson_level: Optional[str]
    vocabulary_id: int
    word: str
    pronunciation: Optional[str]
    image_url: Optional[str]
    score: float
    initial_score: Optional[float]  # âm đầu
    final_score: Optional[float]  # vần
    tone_score: Optional[float]  # thanh điệu
    transcription: Optional[str]
    practiced_at: str  # ISO datetime (UTC)


class StudentLessonResource(BaseModel):
    """Tài liệu đính kèm (đã duyệt) của bài: theo chủ đề, bài học hoặc từng từ vựng."""
    id: int
    name: str
    resource_type: str
    mime_type: str
    file_size: int
    scope: str = Field(description="CATEGORY (chủ đề) | LESSON (bài học) | VOCABULARY (từ vựng)")
    vocabulary_ids: list[int] = Field(default_factory=list, description="Từ vựng được đính kèm (khi scope = VOCABULARY)")
    url: str = Field(description="URL xem trực tiếp, có hạn dùng")
    download_url: str = Field(description="URL tải về, có hạn dùng")
