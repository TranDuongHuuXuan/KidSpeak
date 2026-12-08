from typing import Optional

from pydantic import BaseModel


class AchievementSummary(BaseModel):
    practiced_words: int
    streak_days: int  # chuỗi hiện tại (tính đến hôm nay, hoặc hôm qua nếu hôm nay chưa học)
    longest_streak: int
    studied_today: bool
    last_practice_date: Optional[str]  # YYYY-MM-DD theo giờ Việt Nam
    badges_earned: int
    badges_total: int


class WeekDay(BaseModel):
    date: str  # YYYY-MM-DD
    studied: bool


class WeeklyGoal(BaseModel):
    week_start: str  # Thứ 2, YYYY-MM-DD
    week_end: str  # Chủ nhật
    unit: str  # "words" — số từ khác nhau đã luyện trong tuần
    target: int
    completed: int
    remaining: int
    progress: float  # 0..1
    achieved: bool
    practice_count: int  # tổng lượt luyện trong tuần
    lessons_completed: int  # số bài hoàn thành trong tuần
    days: list[WeekDay]


class RecentPractice(BaseModel):
    id: int
    vocabulary_id: int
    word: str
    lesson_id: int
    lesson_title: str
    score: Optional[float]
    passed: bool  # điểm ≥ WORD_COMPLETED_MIN_SCORE
    practiced_at: str  # ISO datetime (UTC)


class ActivityDay(BaseModel):
    date: str  # YYYY-MM-DD theo giờ Việt Nam
    practice_count: int
    lessons_completed: int


class PronunciationPoint(BaseModel):
    date: str  # YYYY-MM-DD theo giờ Việt Nam
    average_score: float
    attempts: int


class ComponentScores(BaseModel):
    initial: Optional[float]  # âm đầu
    final: Optional[float]  # vần
    tone: Optional[float]  # thanh điệu


class PronunciationProgress(BaseModel):
    days: int
    from_date: str
    to_date: str
    attempts: int
    average_score: Optional[float]  # None khi chưa luyện trong khoảng này
    practiced_words: int
    good_words: int  # điểm cao nhất ≥ WORD_COMPLETED_MIN_SCORE
    needs_practice_words: int
    component_scores: ComponentScores
    points: list[PronunciationPoint]


class BadgeItem(BaseModel):
    id: str
    icon: str
    name: str
    description: str
    earned: bool
    earned_at: Optional[str]  # ISO datetime (UTC) — riêng huy hiệu chuỗi ngày là YYYY-MM-DD
    current: int
    target: int
    progress: float  # 0..1
