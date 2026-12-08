"""Schema cho trang Chủ đề / Chi tiết chủ đề / Kết quả học tập của học viên."""
from typing import Literal, Optional

from pydantic import BaseModel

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
