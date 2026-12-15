"""Dashboard giảng viên (/api/expert/dashboard): chỉ đếm nội dung của chính giảng viên.

Chạy: venv\Scripts\python -m unittest tests.test_expert_dashboard   (trong thư mục backend)
"""
import unittest
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.expert_dashboard_controller import expert_dashboard_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.vocabulary import Vocabulary
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class ExpertDashboardApiTests(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        self.db = self.Session()
        self.addCleanup(self.Session.kw["bind"].dispose)
        self.addCleanup(self.db.close)
        self.ids = seed_users(self.db)
        self.users = {key: load_user(self.db, uid) for key, uid in self.ids.items()}
        self.current = self.users["expert"]

        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        app.include_router(expert_dashboard_router, prefix="/api")

        def override_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)

    def category(self, name, owner="expert", updated=datetime(2026, 12, 1)):
        category = LessonCategory(name=name, expert_id=self.ids[owner], updated_at=updated)
        self.db.add(category)
        self.db.flush()
        return category

    def lesson(self, category, words, owner="expert"):
        lesson = Lesson(category_id=category.id, creator_id=self.ids[owner], title=f"Bài {category.name}", level="BEGINNER")
        self.db.add(lesson)
        self.db.flush()
        self.db.add_all(Vocabulary(lesson_id=lesson.id, word=w, approval_status=status) for w, status in words)
        self.db.flush()

    def test_counts_only_own_content_and_lists_recent_categories(self):
        animals = self.category("Động vật", updated=datetime(2026, 12, 1))
        family = self.category("Gia đình", updated=datetime(2026, 12, 5))
        self.lesson(animals, [("mèo", "approved"), ("chó", "pending")])
        self.lesson(family, [("bà", "approved")])
        self.category("Trống", updated=datetime(2026, 11, 1))
        other = self.category("Của người khác", owner="expert2", updated=datetime(2026, 12, 9))
        self.lesson(other, [("cá", "approved")], owner="expert2")
        self.db.commit()

        response = self.client.get("/api/expert/dashboard")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()["data"]
        self.assertEqual(
            (data["category_count"], data["lesson_count"], data["vocabulary_count"], data["approved_vocabulary_count"]),
            (3, 2, 3, 2),
        )
        recent = data["recent_categories"]
        self.assertEqual([c["name"] for c in recent], ["Gia đình", "Động vật", "Trống"])
        self.assertEqual((recent[1]["lesson_count"], recent[1]["vocabulary_count"]), (1, 2))
        self.assertEqual((recent[2]["lesson_count"], recent[2]["vocabulary_count"]), (0, 0))

    def test_new_expert_gets_zeros_and_students_are_refused(self):
        self.current = self.users["expert2"]
        data = self.client.get("/api/expert/dashboard").json()["data"]
        self.assertEqual((data["category_count"], data["vocabulary_count"], data["recent_categories"]), (0, 0, []))
        self.current = self.users["student"]
        self.assertEqual(self.client.get("/api/expert/dashboard").status_code, 403)


if __name__ == "__main__":
    unittest.main()
