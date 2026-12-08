from typing import Optional

from pydantic import BaseModel


class ScoreComponent(BaseModel):
    key: str  # initial | final | tone
    label: str
    score: int


class SyllableResult(BaseModel):
    """Kết quả một tiếng: chuẩn so với điều máy nghe được."""

    target: str
    heard: str
    initial_target: str
    initial_heard: str
    rhyme_target: str
    rhyme_heard: str
    tone_target: str
    tone_heard: str
    initial_ok: bool
    rhyme_ok: bool
    tone_ok: bool
    # Điểm 0‒100 từng thành phần (khi AI chấm có ràng buộc)
    initial_score: Optional[int] = None
    rhyme_score: Optional[int] = None
    tone_score: Optional[int] = None


class PracticeAttemptBrief(BaseModel):
    score: float
    label: str
    practiced_at: str


class WordPracticeStats(BaseModel):
    attempts: int
    best_score: Optional[float] = None
    latest_score: Optional[float] = None
    completed: bool
    history: list[PracticeAttemptBrief] = []


class PronunciationScoreResult(BaseModel):
    practice_id: int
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
    stats: WordPracticeStats
