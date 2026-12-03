"""Chuyên môn / giới thiệu của giảng viên: PATCH /api/auth/me → hiển thị ở /api/student/experts.

Chạy: venv\\Scripts\\python -m unittest tests.test_expert_profile_fields   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.auth_controller import auth_router
from app.controller.student_expert_controller import student_expert_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class ExpertProfileFieldsTests(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        db = self.Session()
        self.ids = seed_users(db)
        self.users = {key: load_user(db, uid) for key, uid in self.ids.items()}
        db.close()
        self.current = None

        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        app.include_router(auth_router, prefix="/api")
        app.include_router(student_expert_router, prefix="/api")

        def override_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)
        self.addCleanup(self.Session.kw["bind"].dispose)

    def as_user(self, key):
        self.current = self.users[key]
        return self.client

    def test_expert_updates_specialty_and_bio_and_students_see_them(self):
        res = self.as_user("expert").patch("/api/auth/me", json={
            "specialty": "  Luyện phát âm cho trẻ 4–8 tuổi ",
            "bio": "10 năm dạy tiếng Việt cho trẻ mầm non.",
        })
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["data"]["specialty"], "Luyện phát âm cho trẻ 4–8 tuổi")  # đã strip

        experts = self.as_user("student").get("/api/student/experts").json()["data"]
        mine = next(e for e in experts if e["id"] == self.ids["expert"])
        self.assertEqual(mine["specialty"], "Luyện phát âm cho trẻ 4–8 tuổi")
        self.assertEqual(mine["bio"], "10 năm dạy tiếng Việt cho trẻ mầm non.")
        detail = self.client.get(f"/api/student/experts/{self.ids['expert']}").json()["data"]
        self.assertEqual(detail["bio"], "10 năm dạy tiếng Việt cho trẻ mầm non.")

    def test_empty_string_clears_field(self):
        self.as_user("expert").patch("/api/auth/me", json={"specialty": "Phát âm", "bio": "Giới thiệu"})
        res = self.client.patch("/api/auth/me", json={"bio": "   "})
        self.assertEqual(res.status_code, 200, res.text)
        db = self.Session()
        user = db.get(User, self.ids["expert"])
        self.assertEqual((user.specialty, user.bio), ("Phát âm", None))
        db.close()

    def test_non_expert_cannot_set_expert_fields(self):
        res = self.as_user("student").patch("/api/auth/me", json={"specialty": "Hack"})
        self.assertEqual(res.status_code, 403)
        # Cập nhật bình thường của học sinh vẫn hoạt động
        ok = self.client.patch("/api/auth/me", json={"full_name": "Học sinh An Mới"})
        self.assertEqual(ok.status_code, 200, ok.text)

    def test_length_limits(self):
        res = self.as_user("expert").patch("/api/auth/me", json={"bio": "x" * 1001})
        self.assertIn(res.status_code, (400, 422))


if __name__ == "__main__":
    unittest.main()
