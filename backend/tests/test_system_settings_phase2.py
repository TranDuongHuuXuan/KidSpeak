"""Cấu hình hệ thống — giai đoạn 2: tài khoản, bảo mật, Tin nhắn dùng chung.

Chạy: venv\Scripts\python -m unittest tests.test_system_settings_phase2   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from jose import jwt

from app.config.config import settings
from app.controller.auth_controller import auth_router
from app.controller.expert_upgrade_controller import upgrade_router
from app.controller.system_settings_controller import admin_settings_router, system_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.service.change_password_service import password_problem
from app.service.system_settings_service import default_config, system_settings_service
from app.utils.password import hash_password
from tests.chat_fixtures import load_user, make_session_factory, seed_users

PASSWORD = "Matkhau@123"


class ChatAccessTests(unittest.TestCase):
    def test_chat_feature_applies_to_students_and_experts_but_not_admin(self):
        config = default_config()
        config["features"]["chat"]["state"] = "off"
        check = system_settings_service.check_access
        self.assertEqual(check(config, "STUDENT", "/chat/conversations", "GET")["code"], "FEATURE_DISABLED")
        self.assertEqual(check(config, "EXPERT", "/chat/conversations/1/messages", "POST")["code"], "FEATURE_DISABLED")
        self.assertIsNone(check(config, "ADMIN", "/chat/conversations", "GET"))
        config["features"]["chat"]["state"] = "maintenance"
        self.assertEqual(check(config, "STUDENT", "/chat", "GET")["status"], 503)

    def test_password_problem_uses_configured_min_length(self):
        self.assertIsNone(password_problem("cu", "abc12345", "abc12345"))
        self.assertIn("12 ký tự", password_problem("cu", "abc12345", "abc12345", min_length=12))
        # Không bao giờ thấp hơn mức sàn 8 ký tự.
        self.assertIn("8 ký tự", password_problem("cu", "abc1234", "abc1234", min_length=4))


class Phase2ApiTests(unittest.TestCase):
    def setUp(self):
        system_settings_service.invalidate()
        self.addCleanup(system_settings_service.invalidate)
        self.Session = make_session_factory()
        db = self.Session()
        self.ids = seed_users(db)
        student = db.get(User, self.ids["student"])
        student.password = hash_password(PASSWORD)
        student.email = "student@example.com"
        db.commit()
        self.users = {key: load_user(db, uid) for key, uid in self.ids.items()}
        db.close()
        self.current = self.users["admin"]

        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        for router in (auth_router, upgrade_router, system_router, admin_settings_router):
            app.include_router(router, prefix="/api")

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

    def configure(self, **payload):
        self.current = self.users["admin"]
        response = self.client.put("/api/admin/settings", json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["data"]

    def register(self, password=PASSWORD):
        return self.client.post("/api/auth/register", json={
            "full_name": "Bé Na", "email": "na@example.com", "password": password, "date_of_birth": "2018-01-01",
        })

    def test_defaults_are_public(self):
        data = self.client.get("/api/system/status").json()["data"]
        self.assertEqual(data["account"], {"allow_registration": True, "allow_teacher_requests": True})
        self.assertEqual(data["security"], {"password_min_length": 8})
        self.assertEqual(data["features"]["chat"]["role"], "ALL")

    def test_registration_can_be_disabled(self):
        self.configure(account={"allow_registration": False})
        response = self.register()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "REGISTRATION_DISABLED")
        self.configure(account={"allow_registration": True})
        response = self.register()
        self.assertEqual(response.status_code, 201, response.text)

    def test_registration_respects_password_min_length(self):
        self.configure(security={"password_min_length": 12})
        response = self.register("Matkhau@1")
        self.assertEqual(response.status_code, 400)
        self.assertIn("12 ký tự", response.json()["message"])
        self.assertEqual(self.register("Matkhau@12345").status_code, 201)

    def test_login_token_uses_session_minutes(self):
        self.configure(security={"session_minutes": 120})
        response = self.client.post("/api/auth/login", json={"email": "student@example.com", "password": PASSWORD})
        self.assertEqual(response.status_code, 200, response.text)
        claims = jwt.decode(
            response.json()["data"]["access_token"], settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        self.assertEqual(claims["exp"] - claims["iat"], 120 * 60)

    def test_security_values_are_validated(self):
        self.current = self.users["admin"]
        for body in (
            {"security": {"password_min_length": 6}},
            {"security": {"password_min_length": 40}},
            {"security": {"session_minutes": 5}},
        ):
            self.assertEqual(self.client.put("/api/admin/settings", json=body).status_code, 400, body)

    def test_teacher_requests_can_be_disabled(self):
        self.configure(account={"allow_teacher_requests": False})
        self.current = self.users["student"]
        response = self.client.post("/api/expert-upgrade-requests", data={"reason": "Tôi muốn dạy"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "TEACHER_REQUESTS_DISABLED")

    def test_partial_updates_keep_other_sections(self):
        self.configure(account={"allow_registration": False})
        data = self.configure(security={"password_min_length": 10})
        self.assertFalse(data["account"]["allow_registration"])
        self.assertTrue(data["account"]["allow_teacher_requests"])
        self.assertEqual(data["security"]["password_min_length"], 10)


if __name__ == "__main__":
    unittest.main()
