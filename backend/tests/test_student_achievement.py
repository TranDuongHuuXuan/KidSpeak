"""Thành tích học viên: chuỗi ngày học liên tiếp + huy hiệu.

Chạy: venv\\Scripts\\python -m unittest tests.test_student_achievement   (trong thư mục backend)
"""
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.config.config import settings
from app.controller.student_achievement_controller import student_achievement_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.service.learning_path_progress_service import learning_path_progress_service as progress
from app.service.student_achievement_service import (
    current_streak,
    student_achievement_service as service,
    streak_milestones,
)
from tests.chat_fixtures import load_user
from tests.test_learning_path import LearningPathTestBase

TODAY = date(2026, 12, 8)


def at_local(day: date, hour: int = 10) -> datetime:
    """Thời điểm UTC tương ứng với `hour` giờ (giờ Việt Nam) của ngày `day`."""
    return datetime(day.year, day.month, day.day, hour) - timedelta(hours=7)


class StreakHelperTests(unittest.TestCase):
    def test_current_streak_counts_through_today(self):
        days = {TODAY, TODAY - timedelta(days=1), TODAY - timedelta(days=2), TODAY - timedelta(days=4)}
        self.assertEqual(current_streak(days, TODAY), 3)

    def test_streak_kept_when_not_studied_today_yet(self):
        days = {TODAY - timedelta(days=1), TODAY - timedelta(days=2)}
        self.assertEqual(current_streak(days, TODAY), 2)

    def test_streak_broken_after_missing_a_day(self):
        self.assertEqual(current_streak({TODAY - timedelta(days=2)}, TODAY), 0)
        self.assertEqual(current_streak(set(), TODAY), 0)

    def test_milestones_record_first_day_each_length_is_reached(self):
        d = lambda n: date(2026, 11, n)  # noqa: E731
        longest, reached = streak_milestones({d(1), d(2), d(5), d(6), d(7), d(8)})
        self.assertEqual(longest, 4)
        self.assertEqual(reached[2], d(2))
        self.assertEqual(reached[3], d(7))
        self.assertEqual(reached[4], d(8))


class AchievementTestBase(LearningPathTestBase):
    def practice_on(self, vocab_id, score, when, **components):
        session = PracticeSession(user_id=self.student)
        self.db.add(session)
        self.db.flush()
        self.db.add(PracticeDetail(session_id=session.id, vocabulary_id=vocab_id, overall_score=score,
                                   created_at=when, **components))
        self.db.flush()
        progress.on_practice_saved(self.db, self.student, vocab_id)
        self.db.commit()

    def student_user(self):
        return load_user(self.db, self.student)

    def badge(self, badges, badge_id):
        return next(b for b in badges if b["id"] == badge_id)


class AchievementServiceTests(AchievementTestBase):
    def test_new_student_has_nothing(self):
        summary = service.summary(self.db, self.student_user(), today=TODAY)
        self.assertEqual(summary["practiced_words"], 0)
        self.assertEqual(summary["streak_days"], 0)
        self.assertEqual(summary["badges_earned"], 0)
        self.assertIsNone(summary["last_practice_date"])
        badges = service.badges(self.db, self.student_user(), today=TODAY)
        self.assertTrue(all(not b["earned"] and b["progress"] == 0 for b in badges))

    def test_streak_and_badges_from_practice_history(self):
        _, vocab = self.make_lesson("Động vật", words=3)
        self.practice_on(vocab[0], 95, at_local(TODAY - timedelta(days=2)))
        self.practice_on(vocab[1], 40, at_local(TODAY - timedelta(days=1)))
        # 23h giờ Việt Nam hôm nay = 16h UTC — vẫn tính là "hôm nay".
        self.practice_on(vocab[2], 80, at_local(TODAY, hour=23))

        summary = service.summary(self.db, self.student_user(), today=TODAY)
        self.assertEqual(summary["practiced_words"], 3)
        self.assertEqual(summary["streak_days"], 3)
        self.assertEqual(summary["longest_streak"], 3)
        self.assertTrue(summary["studied_today"])
        self.assertEqual(summary["last_practice_date"], TODAY.isoformat())

        badges = service.badges(self.db, self.student_user(), today=TODAY)
        first = self.badge(badges, "first-practice")
        self.assertTrue(first["earned"])
        streak3 = self.badge(badges, "streak-3")
        self.assertTrue(streak3["earned"])
        self.assertEqual(streak3["earned_at"], TODAY.isoformat())
        words10 = self.badge(badges, "words-10")
        self.assertFalse(words10["earned"])
        self.assertEqual(words10["current"], 2)  # điểm 40 chưa tính là hoàn thành
        self.assertAlmostEqual(words10["progress"], 0.2)
        self.assertEqual(self.badge(badges, "great-voice-10")["current"], 1)
        self.assertFalse(self.badge(badges, "first-lesson")["earned"])
        self.assertEqual(summary["badges_earned"], 2)

    def test_completing_a_lesson_earns_first_lesson_badge(self):
        _, vocab = self.make_lesson("Màu sắc", words=2)
        for vocab_id in vocab:
            self.practice_on(vocab_id, 85, at_local(TODAY))
        badge = self.badge(service.badges(self.db, self.student_user(), today=TODAY), "first-lesson")
        self.assertTrue(badge["earned"])
        self.assertIsNotNone(badge["earned_at"])

    def test_other_students_practice_is_ignored(self):
        _, vocab = self.make_lesson("Hoa quả", words=1)
        self.practice(vocab[0], 90, student=self.ids["student2"])
        self.assertEqual(service.summary(self.db, self.student_user(), today=TODAY)["practiced_words"], 0)


class WeeklyGoalAndActivityTests(AchievementTestBase):
    """TODAY = Thứ 3, 08/12/2026 → tuần 07/12 (T2) … 13/12 (CN)."""

    def test_weekly_goal_counts_distinct_words_this_week_only(self):
        _, vocab = self.make_lesson("Động vật", words=3)
        self.practice_on(vocab[0], 90, at_local(date(2026, 12, 6)))  # Chủ nhật tuần trước → không tính
        self.practice_on(vocab[1], 40, at_local(date(2026, 12, 7), hour=0))  # 0h Thứ 2 → tính
        self.practice_on(vocab[1], 70, at_local(TODAY))  # cùng từ → vẫn 1 từ
        self.practice_on(vocab[2], 85, at_local(TODAY))

        with patch.object(settings, "weekly_goal_words", 2):
            goal = service.weekly_goal(self.db, self.student_user(), today=TODAY)
        self.assertEqual((goal["week_start"], goal["week_end"]), ("2026-12-07", "2026-12-13"))
        self.assertEqual(goal["completed"], 2)
        self.assertEqual(goal["target"], 2)
        self.assertTrue(goal["achieved"])
        self.assertEqual(goal["progress"], 1.0)
        self.assertEqual(goal["practice_count"], 3)
        self.assertEqual([d["studied"] for d in goal["days"]], [True, True, False, False, False, False, False])

    def test_weekly_goal_empty_week(self):
        goal = service.weekly_goal(self.db, self.student_user(), today=TODAY)
        self.assertEqual(goal["completed"], 0)
        self.assertEqual(goal["remaining"], goal["target"])
        self.assertFalse(goal["achieved"])

    def test_recent_practices_newest_first_with_word_and_lesson(self):
        _, vocab = self.make_lesson("Màu sắc", words=2)
        self.practice_on(vocab[0], 30, at_local(TODAY - timedelta(days=1)))
        self.practice_on(vocab[1], 88.26, at_local(TODAY))
        recent = service.recent_practices(self.db, self.student_user(), limit=5)
        self.assertEqual([r["word"] for r in recent], ["Màu sắc-1", "Màu sắc-0"])
        self.assertEqual(recent[0]["lesson_title"], "Màu sắc")
        self.assertEqual(recent[0]["score"], 88.3)
        self.assertTrue(recent[0]["passed"])
        self.assertFalse(recent[1]["passed"])
        self.assertEqual(len(service.recent_practices(self.db, self.student_user(), limit=1)), 1)

    def test_activity_groups_by_local_day_within_window(self):
        _, vocab = self.make_lesson("Hoa quả", words=2)
        self.practice_on(vocab[0], 90, at_local(TODAY - timedelta(days=10)))  # ngoài cửa sổ 7 ngày
        self.practice_on(vocab[0], 90, at_local(TODAY - timedelta(days=1)))
        self.practice_on(vocab[1], 90, at_local(TODAY))
        self.practice_on(vocab[1], 95, at_local(TODAY, hour=23))
        activity = service.activity(self.db, self.student_user(), days=7, today=TODAY)
        self.assertEqual([(d["date"], d["practice_count"]) for d in activity],
                         [((TODAY - timedelta(days=1)).isoformat(), 1), (TODAY.isoformat(), 2)])


class PronunciationProgressTests(AchievementTestBase):
    def test_empty_range(self):
        result = service.pronunciation(self.db, self.student_user(), days=7, today=TODAY)
        self.assertIsNone(result["average_score"])
        self.assertEqual((result["good_words"], result["needs_practice_words"], result["points"]), (0, 0, []))
        self.assertEqual(result["from_date"], (TODAY - timedelta(days=6)).isoformat())

    def test_daily_points_and_word_split(self):
        _, vocab = self.make_lesson("Động vật", words=3)
        self.practice_on(vocab[0], 20, at_local(TODAY - timedelta(days=8)))  # ngoài 7 ngày → bỏ qua
        self.practice_on(vocab[0], 40, at_local(TODAY - timedelta(days=2)), tone_score=30)
        self.practice_on(vocab[0], 80, at_local(TODAY - timedelta(days=2)), tone_score=90)  # cùng ngày
        self.practice_on(vocab[1], 30, at_local(TODAY), initial_consonant_score=50)
        self.practice_on(vocab[2], 95, at_local(TODAY, hour=23))

        result = service.pronunciation(self.db, self.student_user(), days=7, today=TODAY)
        self.assertEqual(result["attempts"], 4)
        self.assertEqual(result["average_score"], 61.2)  # (40+80+30+95)/4 = 61.25
        self.assertEqual(result["points"], [
            {"date": (TODAY - timedelta(days=2)).isoformat(), "average_score": 60.0, "attempts": 2},
            {"date": TODAY.isoformat(), "average_score": 62.5, "attempts": 2},
        ])
        # vocab0 cao nhất 80 → tốt; vocab1 30 → cần luyện; vocab2 95 → tốt
        self.assertEqual((result["practiced_words"], result["good_words"], result["needs_practice_words"]), (3, 2, 1))
        self.assertEqual(result["component_scores"], {"initial": 50.0, "final": None, "tone": 60.0})

        wider = service.pronunciation(self.db, self.student_user(), days=30, today=TODAY)
        self.assertEqual(wider["attempts"], 5)


class AchievementApiTests(LearningPathTestBase):
    def setUp(self):
        super().setUp()
        self.current = load_user(self.db, self.student)
        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        app.include_router(student_achievement_router, prefix="/api")

        def override_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)

    def test_student_gets_summary_and_badges(self):
        _, vocab = self.make_lesson("Đồ vật", words=1)
        self.practice(vocab[0], 90)

        summary = self.client.get("/api/student/achievements/summary")
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertEqual(summary.json()["data"]["practiced_words"], 1)
        self.assertEqual(summary.json()["data"]["streak_days"], 1)

        badges = self.client.get("/api/student/achievements/badges")
        self.assertEqual(badges.status_code, 200, badges.text)
        data = badges.json()["data"]
        self.assertEqual(len(data), summary.json()["data"]["badges_total"])
        self.assertTrue(next(b for b in data if b["id"] == "first-practice")["earned"])

        for url in ("weekly-goal", "recent?limit=5", "activity?days=30", "pronunciation?days=30"):
            response = self.client.get(f"/api/student/achievements/{url}")
            self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.client.get("/api/student/achievements/weekly-goal").json()["data"]["completed"], 1)
        self.assertEqual(self.client.get("/api/student/achievements/recent").json()["data"][0]["word"], "Đồ vật-0")
        self.assertEqual(self.client.get("/api/student/achievements/recent?limit=0").status_code, 422)

    def test_non_student_is_forbidden(self):
        self.current = load_user(self.db, self.expert)
        self.assertEqual(self.client.get("/api/student/achievements/summary").status_code, 403)
        for url in ("badges", "weekly-goal", "recent", "activity", "pronunciation"):
            self.assertEqual(self.client.get(f"/api/student/achievements/{url}").status_code, 403)
