"""Test API danh sách học viên của Expert.

Chạy: venv\\Scripts\\python -m unittest tests.test_expert_student_api   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller.expert_student_controller import expert_student_router
from app.core.database import get_db
from app.core.security import get_current_user
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class ExpertStudentApiTests(unittest.TestCase):
    def setUp(self):
        Session = make_session_factory()
        setup_db = Session()
        self.ids = seed_users(setup_db)
        self.users = {key: load_user(setup_db, user_id) for key, user_id in self.ids.items()}
        setup_db.close()
        self.current = None

        app = FastAPI()
        app.include_router(expert_student_router, prefix="/api")

        def override_db():
            db = Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)
        self.addCleanup(Session.kw["bind"].dispose)

    def get_as(self, key, **params):
        self.current = self.users[key]
        return self.client.get("/api/expert/students", params=params)

    def test_expert_sees_only_own_students(self):
        response = self.get_as("expert")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        ids = {item["id"] for item in body["data"]}
        self.assertEqual(ids, {self.ids["student"], self.ids["locked_student"]})
        self.assertEqual(body["pagination"]["total"], 2)
        locked = next(item for item in body["data"] if item["id"] == self.ids["locked_student"])
        self.assertFalse(locked["is_active"])
        self.assertIn("enrolled_at", locked)
        self.assertNotIn("password", locked)

    def test_get_single_student_only_if_assigned(self):
        self.current = self.users["expert"]
        ok = self.client.get(f"/api/expert/students/{self.ids['student']}")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["data"]["id"], self.ids["student"])
        self.assertEqual(self.client.get(f"/api/expert/students/{self.ids['student2']}").status_code, 404)

    def test_expert_without_students_gets_empty_list(self):
        response = self.get_as("expert2")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"], [])
        self.assertEqual(response.json()["pagination"]["total"], 0)

    def test_pagination(self):
        body = self.get_as("expert", skip=1, limit=1).json()
        self.assertEqual(len(body["data"]), 1)
        self.assertTrue(body["pagination"]["has_prev"])
        self.assertFalse(body["pagination"]["has_next"])

    def test_non_expert_is_forbidden(self):
        self.assertEqual(self.get_as("student").status_code, 403)
        self.assertEqual(self.get_as("admin").status_code, 403)


if __name__ == "__main__":
    unittest.main()
