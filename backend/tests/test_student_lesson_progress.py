"""Bài học của học viên: tiến độ theo bài, chi tiết bài + từng từ, lịch sử luyện.

Chạy: venv\\Scripts\\python -m unittest tests.test_student_lesson_progress   (trong thư mục backend)
"""
from datetime import datetime, timedelta
from unittest.mock import patch

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.student_lesson_controller import student_lesson_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.vocabulary import Vocabulary
from app.service.lesson_service import lesson_service
from app.service.learning_path_progress_service import learning_path_progress_service as progress
from tests.chat_fixtures import load_user
from tests.test_learning_path import LearningPathTestBase

T0 = datetime(2026, 12, 1, 3, 0)


class StudentLessonApiTests(LearningPathTestBase):
    def setUp(self):
        super().setUp()
        self.current = load_user(self.db, self.student)
        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        app.include_router(student_lesson_router, prefix="/api")

        def override_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)

    def practice_at(self, vocab_id, score, minutes=0, student=None, **components):
        student_id = student or self.student
        session = PracticeSession(user_id=student_id)
        self.db.add(session)
        self.db.flush()
        self.db.add(PracticeDetail(session_id=session.id, vocabulary_id=vocab_id, overall_score=score,
                                   created_at=T0 + timedelta(minutes=minutes), **components))
        self.db.flush()
        progress.on_practice_saved(self.db, student_id, vocab_id)
        self.db.commit()

    def get(self, url):
        response = self.client.get(f"/api/student/lessons{url}")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["data"]

    # ── /progress ────────────────────────────────────────────────────────────
    def test_progress_lists_every_open_lesson_with_word_counts(self):
        animals, animal_words = self.make_lesson("Động vật", words=2)
        colors, _ = self.make_lesson("Màu sắc", words=3)
        hidden, _ = self.make_lesson("Chưa duyệt", words=1, approved=False)
        self.db.add(Vocabulary(lesson_id=colors, word="chờ duyệt", approval_status="pending"))
        self.db.commit()

        self.practice_at(animal_words[0], 30, minutes=1)
        self.practice_at(animal_words[0], 80, minutes=2)  # điểm cao nhất 80 → từ hoàn thành
        self.practice_at(animal_words[1], 20, minutes=3)

        rows = {row["lesson_id"]: row for row in self.get("/progress")}
        self.assertNotIn(hidden, rows)
        self.assertEqual(rows[colors]["word_count"], 3)  # từ chờ duyệt không tính
        self.assertEqual(rows[colors]["status"], "NOT_STARTED")
        animal = rows[animals]
        self.assertEqual((animal["word_count"], animal["practiced_words"], animal["completed_words"]), (2, 2, 1))
        self.assertEqual((animal["progress"], animal["attempts"], animal["status"]), (50, 3, "IN_PROGRESS"))
        self.assertEqual(animal["avg_score"], 50.0)  # TB điểm cao nhất (80 + 20) / 2
        self.assertEqual(animal["last_practiced_at"], (T0 + timedelta(minutes=3)).isoformat())
        self.assertIsNone(animal["completed_at"])

    def test_completed_lesson_has_completion_time(self):
        lesson, words = self.make_lesson("Hoa quả", words=1)
        self.practice_at(words[0], 90)
        row = next(r for r in self.get("/progress") if r["lesson_id"] == lesson)
        self.assertEqual((row["status"], row["progress"]), ("COMPLETED", 100))
        self.assertIsNotNone(row["completed_at"])

    def test_other_students_practice_is_not_counted(self):
        lesson, words = self.make_lesson("Đồ vật", words=1)
        self.practice_at(words[0], 90, student=self.ids["student2"])
        row = next(r for r in self.get("/progress") if r["lesson_id"] == lesson)
        self.assertEqual((row["attempts"], row["status"]), (0, "NOT_STARTED"))

    # ── /{lesson_id} ─────────────────────────────────────────────────────────
    def test_lesson_detail_returns_approved_words_with_stats(self):
        lesson, words = self.make_lesson("Gia đình", words=2)
        self.db.add(Vocabulary(lesson_id=lesson, word="bị ẩn", approval_status="rejected"))
        self.db.commit()
        self.practice_at(words[0], 90, minutes=1)
        self.practice_at(words[0], 40, minutes=2)

        data = self.get(f"/{lesson}")
        self.assertEqual(data["title"], "Gia đình")
        self.assertEqual([w["word"] for w in data["vocabularies"]], ["Gia đình-0", "Gia đình-1"])
        first, second = data["vocabularies"]
        self.assertEqual((first["attempts"], first["best_score"], first["last_score"]), (2, 90.0, 40.0))
        self.assertTrue(first["completed"])
        self.assertEqual((second["attempts"], second["best_score"], second["completed"]), (0, None, False))
        self.assertEqual(data["progress"]["completed_words"], 1)
        self.assertEqual(data["progress"]["word_count"], 2)

    def test_word_image_key_is_returned_as_signed_url(self):
        lesson, words = self.make_lesson("Đồ chơi", words=1)
        self.db.get(Vocabulary, words[0]).image_url = "vocabularies/bong.png"
        self.db.commit()
        self.practice_at(words[0], 70)

        class FakeMedia:
            def get_file_url(self, key):
                return f"https://media.test/{key}?sig=1"

        with patch.object(lesson_service, "media", FakeMedia()):
            word = self.get(f"/{lesson}")["vocabularies"][0]
            history = self.get("/practice-history")
        self.assertEqual(word["image_url"], "https://media.test/vocabularies/bong.png?sig=1")
        self.assertEqual(history[0]["image_url"], "https://media.test/vocabularies/bong.png?sig=1")

    def test_unapproved_or_missing_lesson_is_404(self):
        hidden, _ = self.make_lesson("Chưa duyệt", approved=False)
        self.assertEqual(self.client.get(f"/api/student/lessons/{hidden}").status_code, 404)
        self.assertEqual(self.client.get("/api/student/lessons/99999").status_code, 404)

    # ── /practice-history ────────────────────────────────────────────────────
    def test_practice_history_newest_first_with_components(self):
        lesson, words = self.make_lesson("Con vật", words=2)
        self.practice_at(words[0], 60, minutes=1, initial_consonant_score=70, tone_score=50)
        self.practice_at(words[1], 85.55, minutes=2)
        history = self.get("/practice-history")
        self.assertEqual([h["word"] for h in history], ["Con vật-1", "Con vật-0"])
        self.assertEqual(history[0]["score"], 85.5)
        self.assertEqual(history[0]["lesson_id"], lesson)
        self.assertEqual((history[1]["initial_score"], history[1]["final_score"], history[1]["tone_score"]), (70, None, 50))
        self.assertEqual(len(self.get("/practice-history?limit=1")), 1)

    def test_routes_are_student_only(self):
        lesson, _ = self.make_lesson("Bài A")
        self.current = load_user(self.db, self.expert)
        for url in ("/progress", "/practice-history", f"/{lesson}"):
            self.assertEqual(self.client.get(f"/api/student/lessons{url}").status_code, 403)
