"""Cấu hình hệ thống — giai đoạn 3: banner thông báo hệ thống.

Chạy: venv\Scripts\python -m unittest tests.test_system_banner   (trong thư mục backend)
"""
import unittest
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller.system_settings_controller import admin_settings_router, system_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.service.system_settings_service import default_config, system_settings_service
from tests.chat_fixtures import load_user, make_session_factory, seed_users


def at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class ActiveBannerTests(unittest.TestCase):
    def config(self, **banner):
        config = default_config()
        config["banner"].update({"enabled": True, "message": "Chào tuần mới!", **banner})
        return config

    def test_disabled_or_empty_banner_is_hidden(self):
        self.assertIsNone(system_settings_service.active_banner(default_config()))
        self.assertIsNone(system_settings_service.active_banner(self.config(message="")))

    def test_time_window(self):
        config = self.config(starts_at="2026-12-10T00:00:00Z", ends_at="2026-12-12T00:00:00Z", revision=3)
        active = system_settings_service.active_banner
        self.assertIsNone(active(config, at("2026-12-09T23:59:00Z")))
        banner = active(config, at("2026-12-11T08:00:00Z"))
        self.assertEqual(banner["id"], 3)
        self.assertEqual(banner["message"], "Chào tuần mới!")
        self.assertIsNone(active(config, at("2026-12-12T00:00:00Z")))

    def test_public_status_contains_banner(self):
        status = system_settings_service.public_status(self.config(audience="STUDENT", tone="warning"))
        self.assertEqual(status["banner"]["audience"], "STUDENT")
        self.assertEqual(status["banner"]["tone"], "warning")
        self.assertIsNone(system_settings_service.public_status(default_config())["banner"])


class BannerApiTests(unittest.TestCase):
    def setUp(self):
        system_settings_service.invalidate()
        self.addCleanup(system_settings_service.invalidate)
        self.Session = make_session_factory()
        db = self.Session()
        ids = seed_users(db)
        self.users = {key: load_user(db, uid) for key, uid in ids.items()}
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

    def put(self, banner):
        return self.client.put("/api/admin/settings", json={"banner": banner})

    def test_enable_banner_and_read_publicly(self):
        response = self.put({"enabled": True, "message": " Cuối tuần có thử thách mới! ", "tone": "success"})
        self.assertEqual(response.status_code, 200, response.text)
        saved = response.json()["data"]["banner"]
        self.assertEqual(saved["message"], "Cuối tuần có thử thách mới!")
        self.assertEqual(saved["revision"], 1)
        banner = self.client.get("/api/system/status").json()["data"]["banner"]
        self.assertEqual(banner, {
            "id": 1, "message": "Cuối tuần có thử thách mới!", "tone": "success",
            "audience": "ALL", "dismissible": True, "ends_at": None,
        })

    def test_revision_changes_only_when_content_changes(self):
        self.put({"enabled": True, "message": "A"})
        self.assertEqual(self.put({"message": "A"}).json()["data"]["banner"]["revision"], 1)
        self.assertEqual(self.put({"message": "B"}).json()["data"]["banner"]["revision"], 2)
        # Đổi phần khác của cấu hình không làm banner hiện lại.
        response = self.client.put("/api/admin/settings", json={"account": {"allow_registration": False}})
        self.assertEqual(response.json()["data"]["banner"]["revision"], 2)

    def test_validation(self):
        self.assertEqual(self.put({"enabled": True, "message": "  "}).status_code, 400)
        self.assertEqual(self.put({"enabled": True, "message": "x" * 301}).status_code, 422)
        self.assertEqual(self.put({"enabled": True, "message": "x", "tone": "red"}).status_code, 422)
        response = self.put({
            "enabled": True, "message": "x",
            "starts_at": "2026-12-12T10:00:00+07:00", "ends_at": "2026-12-12T09:00:00+07:00",
        })
        self.assertEqual(response.status_code, 400)

    def test_times_are_stored_in_utc(self):
        data = self.put({
            "enabled": True, "message": "x",
            "starts_at": "2026-12-12T10:00:00+07:00", "ends_at": "2026-12-13T10:00:00+07:00",
        }).json()["data"]["banner"]
        self.assertEqual(data["starts_at"], "2026-12-12T03:00:00Z")
        self.assertEqual(data["ends_at"], "2026-12-13T03:00:00Z")

    def test_admin_only(self):
        self.current = self.users["expert"]
        self.assertEqual(self.put({"enabled": False}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
