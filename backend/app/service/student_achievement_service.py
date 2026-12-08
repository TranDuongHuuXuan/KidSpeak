"""Thành tích của học viên: chuỗi ngày học liên tiếp, huy hiệu, mục tiêu tuần, hoạt động.

Mọi số liệu được TÍNH TỪ DỮ LIỆU GỐC, không lưu bảng riêng:
    - practice_details (+ practice_sessions.user_id)  → ngày học, số từ đã luyện / hoàn thành, điểm cao
    - student_topic_progress (COMPLETED)              → bài học hoàn thành
    - student_learning_paths (STANDARD, COMPLETED)    → cấp độ hoàn thành

Nhờ vậy huy hiệu luôn khớp với tiến độ thật, không cần migration và không bị lệch khi
giảng viên sửa bài. Thời điểm đạt huy hiệu (earned_at) là lúc sự kiện thứ N xảy ra.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.config.config import settings
from app.models.learning_path import PATH_TYPE_STANDARD, LearningPath
from app.models.lesson import Lesson
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.student_learning_path import SLP_COMPLETED, StudentLearningPath
from app.models.student_topic_progress import TOPIC_COMPLETED, StudentTopicProgress
from app.models.user import User
from app.models.vocabulary import Vocabulary

# Thời gian trong DB là UTC (datetime.utcnow); "một ngày học" tính theo giờ Việt Nam.
LOCAL_UTC_OFFSET = timedelta(hours=7)
GREAT_SCORE = 90.0


@dataclass(frozen=True)
class BadgeDefinition:
    id: str
    icon: str
    name: str
    description: str
    metric: str  # practices | streak | completed_words | great_words | lessons | levels
    target: int


BADGES: tuple[BadgeDefinition, ...] = (
    BadgeDefinition("first-practice", "🌱", "Người mới bắt đầu", "Luyện phát âm từ đầu tiên.", "practices", 1),
    BadgeDefinition("streak-3", "🔥", "Chăm chỉ học tập", "Học liên tục 3 ngày.", "streak", 3),
    BadgeDefinition("streak-7", "🗓️", "Một tuần không nghỉ", "Học liên tục 7 ngày.", "streak", 7),
    BadgeDefinition("words-10", "📚", "Chinh phục 10 từ", "Hoàn thành 10 từ vựng.", "completed_words", 10),
    BadgeDefinition("words-50", "🧠", "Chuyên gia từ vựng", "Hoàn thành 50 từ vựng.", "completed_words", 50),
    BadgeDefinition("great-voice-10", "🎤", "Bé phát âm hay", "Đạt từ 90 điểm trở lên ở 10 từ.", "great_words", 10),
    BadgeDefinition("first-lesson", "⭐", "Bài học đầu tiên", "Hoàn thành trọn vẹn một bài học.", "lessons", 1),
    BadgeDefinition("lessons-5", "🏆", "Học sinh xuất sắc", "Hoàn thành 5 bài học.", "lessons", 5),
    BadgeDefinition("level-up", "🚀", "Lên cấp", "Hoàn thành một cấp độ lộ trình.", "levels", 1),
)


def local_date(value: datetime) -> date:
    return (value + LOCAL_UTC_OFFSET).date()


def local_today() -> date:
    return local_date(datetime.utcnow())


def utc_start_of(day: date) -> datetime:
    """Thời điểm UTC ứng với 0h (giờ Việt Nam) của ngày `day`."""
    return datetime(day.year, day.month, day.day) - LOCAL_UTC_OFFSET


def week_bounds(today: date) -> tuple[date, date]:
    """(Thứ 2, Chủ nhật) của tuần chứa `today`."""
    monday = today - timedelta(days=today.weekday())
    return monday, monday + timedelta(days=6)


def current_streak(days: set[date], today: date) -> int:
    """Số ngày học liên tiếp tính đến hôm nay; chưa học hôm nay thì tính đến hôm qua (chuỗi chưa đứt)."""
    cursor = today if today in days else today - timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def streak_milestones(days: set[date]) -> tuple[int, dict[int, date]]:
    """(chuỗi dài nhất, {độ dài chuỗi: ngày ĐẦU TIÊN chuỗi đạt độ dài đó})."""
    longest, run, previous = 0, 0, None
    reached: dict[int, date] = {}
    for day in sorted(days):
        run = run + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        previous = day
        if run > longest:
            longest = run
            reached[run] = day
    return longest, reached


class StudentAchievementService:
    def _practice_rows(self, db: Session, student_id: int) -> list[tuple[int, float | None, datetime]]:
        """(vocabulary_id, overall_score, created_at) của mọi lần luyện từ đã duyệt, theo thời gian."""
        return (
            db.query(PracticeDetail.vocabulary_id, PracticeDetail.overall_score, PracticeDetail.created_at)
            .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
            .join(Vocabulary, Vocabulary.id == PracticeDetail.vocabulary_id)
            .filter(PracticeSession.user_id == student_id, Vocabulary.approval_status == "approved")
            .order_by(PracticeDetail.created_at, PracticeDetail.id)
            .all()
        )

    def _collect(self, db: Session, student_id: int, today: date) -> dict:
        rows = self._practice_rows(db, student_id)

        practiced, completed, great = set(), {}, {}
        for vocab_id, score, created_at in rows:
            practiced.add(vocab_id)
            if score is None:
                continue
            if score >= settings.word_completed_min_score:
                completed.setdefault(vocab_id, created_at)
            if score >= GREAT_SCORE:
                great.setdefault(vocab_id, created_at)

        days = {local_date(created_at) for _, _, created_at in rows}
        longest, streak_reached = streak_milestones(days)

        lessons_completed_at = sorted(
            at for (at,) in db.query(StudentTopicProgress.completed_at).filter(
                StudentTopicProgress.student_id == student_id,
                StudentTopicProgress.status == TOPIC_COMPLETED,
            )
        if at is not None)
        levels_completed_at = sorted(
            at for (at,) in db.query(StudentLearningPath.completed_at)
            .join(LearningPath, LearningPath.id == StudentLearningPath.path_id)
            .filter(
                StudentLearningPath.student_id == student_id,
                StudentLearningPath.status == SLP_COMPLETED,
                LearningPath.path_type == PATH_TYPE_STANDARD,
            )
        if at is not None)

        # metric → (giá trị hiện tại, danh sách thời điểm của từng sự kiện theo thứ tự)
        return {
            "practiced_words": len(practiced),
            "days": days,
            "today": today,
            "longest_streak": longest,
            "streak_reached": streak_reached,
            "events": {
                "practices": [created_at for _, _, created_at in rows],
                "completed_words": sorted(completed.values()),
                "great_words": sorted(great.values()),
                "lessons": lessons_completed_at,
                "levels": levels_completed_at,
            },
        }

    @staticmethod
    def _evaluate(badge: BadgeDefinition, data: dict) -> dict:
        if badge.metric == "streak":
            value = data["longest_streak"]
            reached = data["streak_reached"].get(badge.target)
            earned_at = reached.isoformat() if reached else None
        else:
            events = data["events"][badge.metric]
            value = len(events)
            earned_at = events[badge.target - 1].isoformat() if value >= badge.target else None
        earned = value >= badge.target
        return {
            "id": badge.id,
            "icon": badge.icon,
            "name": badge.name,
            "description": badge.description,
            "earned": earned,
            "earned_at": earned_at,
            "current": min(value, badge.target),
            "target": badge.target,
            "progress": 1.0 if earned else round(value / badge.target, 4),
        }

    @staticmethod
    def _lessons_completed_since(db: Session, student_id: int, since: datetime) -> list[datetime]:
        return [
            at for (at,) in db.query(StudentTopicProgress.completed_at).filter(
                StudentTopicProgress.student_id == student_id,
                StudentTopicProgress.status == TOPIC_COMPLETED,
                StudentTopicProgress.completed_at >= since,
            )
        ]

    # ── API ──────────────────────────────────────────────────────────────────
    def weekly_goal(self, db: Session, student: User, today: date | None = None) -> dict:
        """Mục tiêu tuần: luyện đủ `WEEKLY_GOAL_WORDS` từ khác nhau trong tuần (Thứ 2 → Chủ nhật)."""
        today = today or local_today()
        monday, sunday = week_bounds(today)
        since = utc_start_of(monday)
        rows = [row for row in self._practice_rows(db, student.id) if row[2] >= since]
        words = {vocab_id for vocab_id, _, _ in rows}
        studied_days = {local_date(created_at) for _, _, created_at in rows}
        target = settings.weekly_goal_words
        completed = len(words)
        return {
            "week_start": monday.isoformat(),
            "week_end": sunday.isoformat(),
            "unit": "words",
            "target": target,
            "completed": completed,
            "remaining": max(target - completed, 0),
            "progress": min(round(completed / target, 4), 1.0),
            "achieved": completed >= target,
            "practice_count": len(rows),
            "lessons_completed": len(self._lessons_completed_since(db, student.id, since)),
            "days": [
                {"date": (monday + timedelta(days=i)).isoformat(), "studied": monday + timedelta(days=i) in studied_days}
                for i in range(7)
            ],
        }

    def recent_practices(self, db: Session, student: User, limit: int = 10) -> list[dict]:
        """Các lần luyện phát âm gần nhất (mới nhất trước)."""
        rows = (
            db.query(PracticeDetail, Vocabulary.word, Lesson.id, Lesson.title)
            .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
            .join(Vocabulary, Vocabulary.id == PracticeDetail.vocabulary_id)
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .filter(PracticeSession.user_id == student.id)
            .order_by(PracticeDetail.created_at.desc(), PracticeDetail.id.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": detail.id,
                "vocabulary_id": detail.vocabulary_id,
                "word": word,
                "lesson_id": lesson_id,
                "lesson_title": lesson_title,
                "score": round(detail.overall_score, 1) if detail.overall_score is not None else None,
                "passed": detail.overall_score is not None and detail.overall_score >= settings.word_completed_min_score,
                "practiced_at": detail.created_at.isoformat(),
            }
            for detail, word, lesson_id, lesson_title in rows
        ]

    def pronunciation(self, db: Session, student: User, days: int = 7, today: date | None = None) -> dict:
        """Tiến bộ phát âm trong `days` ngày gần nhất (giờ Việt Nam).

        - points: điểm TB của mọi lượt luyện trong từng ngày (chỉ ngày có luyện), cũ → mới.
        - good_words / needs_practice_words: chia các từ đã luyện theo điểm CAO NHẤT trong khoảng
          (≥ / < WORD_COMPLETED_MIN_SCORE) — tổng hai số = practiced_words.
        - component_scores: điểm TB âm đầu / vần / thanh điệu (None nếu AI chưa chấm phần đó).
        """
        today = today or local_today()
        first_day = today - timedelta(days=days - 1)
        rows = (
            db.query(
                PracticeDetail.vocabulary_id,
                PracticeDetail.overall_score,
                PracticeDetail.initial_consonant_score,
                PracticeDetail.final_consonant_score,
                PracticeDetail.tone_score,
                PracticeDetail.created_at,
            )
            .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
            .filter(
                PracticeSession.user_id == student.id,
                PracticeDetail.created_at >= utc_start_of(first_day),
                PracticeDetail.overall_score.isnot(None),
            )
            .all()
        )
        rows = [row for row in rows if local_date(row.created_at) <= today]

        def mean(values) -> float | None:
            values = [value for value in values if value is not None]
            return round(sum(values) / len(values), 1) if values else None

        per_day: dict[date, list[float]] = {}
        best: dict[int, float] = {}
        for row in rows:
            per_day.setdefault(local_date(row.created_at), []).append(row.overall_score)
            best[row.vocabulary_id] = max(best.get(row.vocabulary_id, row.overall_score), row.overall_score)
        good = sum(1 for score in best.values() if score >= settings.word_completed_min_score)

        return {
            "days": days,
            "from_date": first_day.isoformat(),
            "to_date": today.isoformat(),
            "attempts": len(rows),
            "average_score": mean(row.overall_score for row in rows),
            "practiced_words": len(best),
            "good_words": good,
            "needs_practice_words": len(best) - good,
            "component_scores": {
                "initial": mean(row.initial_consonant_score for row in rows),
                "final": mean(row.final_consonant_score for row in rows),
                "tone": mean(row.tone_score for row in rows),
            },
            "points": [
                {"date": day.isoformat(), "average_score": mean(scores), "attempts": len(scores)}
                for day, scores in sorted(per_day.items())
            ],
        }

    def activity(self, db: Session, student: User, days: int = 84, today: date | None = None) -> list[dict]:
        """Số lần luyện + số bài hoàn thành theo từng ngày trong `days` ngày gần nhất (chỉ ngày có hoạt động)."""
        today = today or local_today()
        since = utc_start_of(today - timedelta(days=days - 1))
        per_day: dict[date, dict] = {}

        def bucket(day: date) -> dict:
            return per_day.setdefault(day, {"date": day.isoformat(), "practice_count": 0, "lessons_completed": 0})

        for (created_at,) in (
            db.query(PracticeDetail.created_at)
            .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
            .filter(PracticeSession.user_id == student.id, PracticeDetail.created_at >= since)
        ):
            bucket(local_date(created_at))["practice_count"] += 1
        for completed_at in self._lessons_completed_since(db, student.id, since):
            bucket(local_date(completed_at))["lessons_completed"] += 1
        return [per_day[day] for day in sorted(per_day) if day <= today]

    def badges(self, db: Session, student: User, today: date | None = None) -> list[dict]:
        data = self._collect(db, student.id, today or local_today())
        return [self._evaluate(badge, data) for badge in BADGES]

    def summary(self, db: Session, student: User, today: date | None = None) -> dict:
        data = self._collect(db, student.id, today or local_today())
        badges = [self._evaluate(badge, data) for badge in BADGES]
        days = data["days"]
        return {
            "practiced_words": data["practiced_words"],
            "streak_days": current_streak(days, data["today"]),
            "longest_streak": data["longest_streak"],
            "studied_today": data["today"] in days,
            "last_practice_date": max(days).isoformat() if days else None,
            "badges_earned": sum(1 for badge in badges if badge["earned"]),
            "badges_total": len(badges),
        }


student_achievement_service = StudentAchievementService()
