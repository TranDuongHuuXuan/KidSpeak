"""Cấu hình hệ thống — giai đoạn 1: bảo trì toàn hệ thống + trạng thái chức năng.

Chạy: venv\\Scripts\\python -m unittest tests.test_system_settings   (trong thư mục backend)
"""
import unittest
from unittest.mock import patch

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app.controller.system_settings_controller import admin_settings_router, system_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.middleware.auth_middleware import AuthMiddleware
from app.models.system_setting import SystemSetting
from app.service.system_settings_service import (
    STATE_ACTIVE,
    default_config,
    system_settings_service,
)
from tests.chat_fixtures import load_user, make_session_factory, seed_users


def config_with(features=None, maintenance=None):
    config = default_config()
    for key, state in (features or {}).items():
        config["features"][key]["state"] = state
    if maintenance:
        config["maintenance"].update(maintenance)
    return config


class CheckAccessTests(unittest.TestCase):
    check = staticmethod(system_settings_service.check_access)

    def test_default_allows_everything(self):
        config = default_config()
        self.assertIsNone(self.check(config, "STUDENT", "/student/pronunciation/1/score", "POST"))
        self.assertIsNone(self.check(config, "EXPERT", "/expert/learning-resources", "GET"))

    def test_feature_maintenance_returns_503_for_its_role_only(self):
        config = config_with({"student.pronunciation": "maintenance"})
        blocked = self.check(config, "STUDENT", "/student/pronunciation/1/score", "POST")
        self.assertEqual(blocked["status"], 503)
        self.assertEqual(blocked["code"], "FEATURE_MAINTENANCE")
        self.assertEqual(blocked["feature"], "student.pronunciation")
        self.assertIn("Luyện phát âm", blocked["message"])
        self.assertIsNone(self.check(config, "EXPERT", "/student/pronunciation/1/score", "POST"))
        self.assertIsNone(self.check(config, "ADMIN", "/student/pronunciation/1/score", "POST"))

    def test_feature_off_returns_403_with_custom_message(self):
        config = config_with({"student.teachers": "off"})
        config["features"]["student.teachers"]["message"] = "Tạm dừng đăng ký đến hết tháng."
        blocked = self.check(config, "STUDENT", "/student/experts", "GET")
        self.assertEqual(blocked["status"], 403)
        self.assertEqual(blocked["code"], "FEATURE_DISABLED")
        self.assertEqual(blocked["message"], "Tạm dừng đăng ký đến hết tháng.")

    def test_shared_apis_are_not_blocked(self):
        config = config_with({"student.topics": "off", "student.results": "off", "student.achievements": "off"})
        for path in ("/student/lessons", "/student/learning-paths", "/student/achievements/summary"):
            self.assertIsNone(self.check(config, "STUDENT", path, "GET"), path)

    def test_expert_content_blocks_writes_only(self):
        config = config_with({"expert.content": "maintenance"})
        self.assertIsNone(self.check(config, "EXPERT", "/lessons", "GET"))
        self.assertIsNone(self.check(config, "EXPERT", "/lessons/3/vocabularies", "GET"))
        self.assertEqual(self.check(config, "EXPERT", "/lessons", "POST")["status"], 503)
        self.assertEqual(self.check(config, "EXPERT", "/lessons/3/vocabularies/9", "PUT")["status"], 503)
        self.assertEqual(self.check(config, "EXPERT", "/lesson-categories/2", "DELETE")["status"], 503)

    def test_expert_students_blocks_detail_but_not_list(self):
        config = config_with({"expert.students": "off"})
        self.assertIsNone(self.check(config, "EXPERT", "/expert/students", "GET"))
        self.assertEqual(self.check(config, "EXPERT", "/expert/students/5", "GET")["status"], 403)

    def test_expert_learning_paths(self):
        config = config_with({"expert.learning_paths": "off"})
        self.assertEqual(self.check(config, "EXPERT", "/expert/learning-paths", "GET")["status"], 403)
        self.assertEqual(self.check(config, "EXPERT", "/expert/students/5/learning-paths/level", "POST")["status"], 403)
        self.assertIsNone(self.check(config, "EXPERT", "/expert/students/5/learning-paths", "GET"))

    def test_global_maintenance_blocks_non_admin_except_auth(self):
        config = config_with(maintenance={"enabled": True, "message": "", "until": "2026-12-10T03:00:00Z"})
        blocked = self.check(config, "STUDENT", "/student/lessons", "GET")
        self.assertEqual(blocked["status"], 503)
        self.assertEqual(blocked["code"], "SYSTEM_MAINTENANCE")
        self.assertEqual(blocked["until"], "2026-12-10T03:00:00Z")
        self.assertTrue(blocked["message"])
        self.assertEqual(self.check(config, "EXPERT", "/notifications", "GET")["status"], 503)
        self.assertIsNone(self.check(config, "STUDENT", "/auth/me", "GET"))
        self.assertIsNone(self.check(config, "ADMIN", "/admin/users", "GET"))

    def test_login_blocked_during_maintenance_except_admin(self):
        config = config_with(maintenance={"enabled": True})
        self.assertEqual(system_settings_service.login_blocked(config, "STUDENT")["code"], "SYSTEM_MAINTENANCE")
        self.assertIsNone(system_settings_service.login_blocked(config, "ADMIN"))
        self.assertIsNone(system_settings_service.login_blocked(default_config(), "EXPERT"))


class SystemSettingsApiTests(unittest.TestCase):
    def setUp(self):
        system_settings_service.invalidate()
        self.addCleanup(system_settings_service.invalidate)
        self.Session = make_session_factory()
        db = self.Session()
        self.ids = seed_users(db)
        self.users = {key: load_user(db, uid) for key, uid in self.ids.items()}
        db.close()
        self.current = self.users["admin"]

        app = FastAPI()
        app.include_router(system_router, prefix="/api")
        app.include_router(admin_settings_router, prefix="/api")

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

    def test_public_status_defaults(self):
        response = self.client.get("/api/system/status")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()["data"]
        self.assertFalse(data["maintenance"]["enabled"])
        self.assertEqual(data["features"]["student.pronunciation"]["state"], STATE_ACTIVE)
        self.assertEqual(data["features"]["expert.resources"]["role"], "EXPERT")

    def test_admin_only(self):
        self.assertEqual(self.as_user("student").get("/api/admin/settings").status_code, 403)
        self.assertEqual(self.as_user("expert").put("/api/admin/settings", json={}).status_code, 403)

    def test_admin_updates_partially_and_records_updater(self):
        client = self.as_user("admin")
        response = client.put("/api/admin/settings", json={
            "features": {"student.pronunciation": {"state": "maintenance", "message": "Nâng cấp AI"}},
        })
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()["data"]
        self.assertEqual(data["features"]["student.pronunciation"], {"state": "maintenance", "message": "Nâng cấp AI"})
        self.assertEqual(data["updated_by"]["id"], self.ids["admin"])
        self.assertTrue(data["updated_at"].endswith("Z"))
        self.assertEqual(len(data["catalog"]), 10)

        response = client.put("/api/admin/settings", json={
            "maintenance": {"enabled": True, "message": "Bảo trì máy chủ", "until": "2026-12-10T10:00:00+07:00"},
        })
        data = response.json()["data"]
        self.assertEqual(data["maintenance"], {"enabled": True, "message": "Bảo trì máy chủ", "until": "2026-12-10T03:00:00Z"})
        # Cập nhật bảo trì không làm mất trạng thái chức năng đã lưu.
        self.assertEqual(data["features"]["student.pronunciation"]["state"], "maintenance")

        status = self.client.get("/api/system/status").json()["data"]
        self.assertTrue(status["maintenance"]["enabled"])
        self.assertEqual(status["features"]["student.pronunciation"]["message"], "Nâng cấp AI")

    def test_rejects_unknown_feature_and_bad_state(self):
        client = self.as_user("admin")
        response = client.put("/api/admin/settings", json={"features": {"student.unknown": {"state": "off"}}})
        self.assertEqual(response.status_code, 400)
        response = client.put("/api/admin/settings", json={"features": {"student.results": {"state": "paused"}}})
        self.assertIn(response.status_code, (400, 422))


class MiddlewareEnforcementTests(unittest.TestCase):
    """Middleware thật: chặn theo vai trò, Admin luôn đi qua."""

    def setUp(self):
        system_settings_service.invalidate()
        self.addCleanup(system_settings_service.invalidate)
        self.Session = make_session_factory()
        db = self.Session()
        self.ids = seed_users(db)
        self.users = {key: load_user(db, uid) for key, uid in self.ids.items()}
        db.close()
        self.addCleanup(self.Session.kw["bind"].dispose)

        router = APIRouter()

        @router.get("/student/experts")
        def experts():
            return {"ok": True}

        @router.get("/student/lessons")
        def lessons():
            return {"ok": True}

        app = FastAPI()
        app.include_router(router, prefix="/api")
        app.add_middleware(AuthMiddleware, api_prefix="/api", session_factory=self.Session)
        self.client = TestClient(app)
        self.current = None

        async def fake_authenticate(request):
            request.state.user = self.current

        patcher = patch("app.middleware.auth_middleware.authenticate_user", fake_authenticate)
        patcher.start()
        self.addCleanup(patcher.stop)

    def save(self, value):
        db = self.Session()
        db.add(SystemSetting(key="system_config", value=value))
        db.commit()
        db.close()
        system_settings_service.invalidate()

    def get(self, user_key, path):
        self.current = self.users[user_key]
        return self.client.get(path, headers={"Authorization": "Bearer x"})

    def test_feature_off_blocks_student_but_not_admin(self):
        self.save(config_with({"student.teachers": "off"}))
        response = self.get("student", "/api/student/experts")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "FEATURE_DISABLED")
        self.assertEqual(self.get("admin", "/api/student/experts").status_code, 200)
        self.assertEqual(self.get("student", "/api/student/lessons").status_code, 200)

    def test_global_maintenance(self):
        self.save(config_with(maintenance={"enabled": True, "message": "Nâng cấp", "until": None}))
        response = self.get("expert", "/api/student/lessons")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"success": False, "code": "SYSTEM_MAINTENANCE", "message": "Nâng cấp", "until": None})
        self.assertEqual(self.get("admin", "/api/student/lessons").status_code, 200)

    def test_missing_table_fails_open(self):
        SystemSetting.__table__.drop(self.Session.kw["bind"])
        self.assertEqual(self.get("student", "/api/student/experts").status_code, 200)


if __name__ == "__main__":
    unittest.main()
