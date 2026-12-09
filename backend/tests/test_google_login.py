"""Đăng nhập bằng Google: POST /api/auth/google.

Chạy: venv\\Scripts\\python -m unittest tests.test_google_login   (trong thư mục backend)
Không gọi Google thật: thay hàm xác minh ID token và hàm tải ảnh bằng hàm giả.
"""
import io
import unittest
from unittest.mock import patch

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from jose import jwt
from PIL import Image

from app.config.config import settings
from app.controller.auth_controller import auth_router
from app.controller.change_password_controller import change_password_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.system_setting import SystemSetting
from app.models.user import User
from app.service.google_auth_service import (
    download_google_avatar,
    google_auth_service,
    google_login_limiter,
)
from app.service.system_settings_service import default_config, system_settings_service
from app.utils.password import hash_password
from tests.chat_fixtures import load_user, make_session_factory, seed_users

CLIENT_ID = "test-client.apps.googleusercontent.com"
CREDENTIAL = "x" * 40


def png_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "orange").save(buffer, format="PNG")
    return buffer.getvalue()


class GoogleLoginTests(unittest.TestCase):
    def setUp(self):
        system_settings_service.invalidate()
        self.addCleanup(system_settings_service.invalidate)
        google_login_limiter.forget("google:testclient")
        self.addCleanup(google_login_limiter.forget, "google:testclient")

        self.Session = make_session_factory()
        db = self.Session()
        self.ids = seed_users(db)
        student = db.get(User, self.ids["student"])
        student.email = "student@example.com"
        student.password = hash_password("Matkhau@123")
        db.commit()
        db.close()
        self.current = None

        self.claims = {
            "iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": "google-sub-1",
            "email": "be.na@gmail.com", "email_verified": True, "name": "Bé Na",
            "picture": "https://lh3.googleusercontent.com/a/abc=s96-c",
        }
        self.verified = []

        def fake_verifier(credential, client_id):
            self.verified.append((credential, client_id))
            if credential == "bad" * 10:
                raise ValueError("Wrong signature")
            return dict(self.claims)

        self.avatar = (png_bytes(), "image/png")
        self.stored = {}
        patches = [
            patch.object(settings, "google_client_id", CLIENT_ID),
            patch.object(google_auth_service, "verifier", fake_verifier),
            patch.object(google_auth_service, "avatar_downloader", lambda url: self.avatar),
            patch("app.service.google_auth_service.media_storage_service.put_bytes",
                  lambda key, data, content_type, metadata: self.stored.update({key: content_type})),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        app.include_router(auth_router, prefix="/api")
        app.include_router(change_password_router, prefix="/api")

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

    def google(self, credential=CREDENTIAL):
        return self.client.post("/api/auth/google", json={"credential": credential})

    def save_config(self, mutate):
        config = default_config()
        mutate(config)
        db = self.Session()
        db.add(SystemSetting(key="system_config", value=config))
        db.commit()
        db.close()
        system_settings_service.invalidate()

    # ── Tạo mới & đăng nhập lại ─────────────────────────────────────────────
    def test_new_email_creates_student_with_avatar(self):
        response = self.google()
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["code"], "201")
        principal = body["data"]["user_principal"]
        self.assertEqual(principal["role_name"], "STUDENT")
        self.assertEqual(principal["auth_provider"], "GOOGLE")
        self.assertEqual(principal["full_name"], "Bé Na")
        self.assertIsNone(principal["date_of_birth"])
        self.assertEqual(self.verified, [(CREDENTIAL, CLIENT_ID)])

        db = self.Session()
        user = db.query(User).filter(User.email == "be.na@gmail.com").one()
        self.assertIsNone(user.password)
        self.assertEqual(user.google_id, "google-sub-1")
        self.assertEqual(user.avatar, f"users/avatars/{user.id}/google.png")
        db.close()
        self.assertEqual(self.stored, {f"users/avatars/{principal['id']}/google.png": "image/png"})

        claims = jwt.decode(body["data"]["access_token"], settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        self.assertEqual(claims["sub"], str(principal["id"]))

    def test_second_login_reuses_account_by_google_id(self):
        first = self.google().json()["data"]["user_principal"]["id"]
        self.claims["email"] = "doi.email@gmail.com"  # email Google đổi nhưng sub giữ nguyên
        response = self.google()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], "200")
        self.assertEqual(response.json()["data"]["user_principal"]["id"], first)

    def test_avatar_failure_does_not_block_signup(self):
        self.avatar = None
        response = self.google()
        self.assertEqual(response.status_code, 200)
        db = self.Session()
        self.assertIsNone(db.query(User).filter(User.google_id == "google-sub-1").one().avatar)
        db.close()

    # ── Email trùng ─────────────────────────────────────────────────────────
    def test_existing_email_is_rejected(self):
        self.claims["email"] = "STUDENT@example.com"
        response = self.google()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "EMAIL_EXISTS")
        db = self.Session()
        self.assertIsNone(db.get(User, self.ids["student"]).google_id)  # không tự liên kết
        db.close()

    # ── Token ───────────────────────────────────────────────────────────────
    def test_invalid_token(self):
        response = self.google("bad" * 10)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["code"], "GOOGLE_TOKEN_INVALID")

    def test_wrong_audience_or_issuer(self):
        self.claims["aud"] = "someone-else"
        self.assertEqual(self.google().json()["code"], "GOOGLE_TOKEN_INVALID")
        self.claims["aud"] = CLIENT_ID
        self.claims["iss"] = "https://evil.example"
        self.assertEqual(self.google().json()["code"], "GOOGLE_TOKEN_INVALID")

    def test_unverified_email(self):
        self.claims["email_verified"] = False
        response = self.google()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "GOOGLE_EMAIL_NOT_VERIFIED")

    def test_not_configured(self):
        with patch.object(settings, "google_client_id", ""):
            response = self.google()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["code"], "GOOGLE_LOGIN_NOT_CONFIGURED")

    # ── Cấu hình hệ thống & trạng thái tài khoản ───────────────────────────
    def test_registration_disabled_blocks_new_but_not_existing(self):
        self.google()  # tạo tài khoản trước
        self.save_config(lambda c: c["account"].update(allow_registration=False))
        self.assertEqual(self.google().status_code, 200)
        self.claims.update(sub="google-sub-2", email="moi@gmail.com")
        response = self.google()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "REGISTRATION_DISABLED")

    def test_global_maintenance_blocks_students(self):
        self.save_config(lambda c: c["maintenance"].update(enabled=True, message="Nâng cấp"))
        response = self.google()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["code"], "SYSTEM_MAINTENANCE")
        db = self.Session()
        self.assertEqual(db.query(User).filter(User.google_id.isnot(None)).count(), 0)
        db.close()

    def test_locked_account(self):
        self.google()
        db = self.Session()
        db.query(User).filter(User.google_id == "google-sub-1").update({User.is_active: False})
        db.commit()
        db.close()
        response = self.google()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["code"], "ACCOUNT_DISABLED")

    def test_session_minutes_applied(self):
        self.save_config(lambda c: c["security"].update(session_minutes=90))
        token = self.google().json()["data"]["access_token"]
        claims = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        self.assertEqual(claims["exp"] - claims["iat"], 90 * 60)

    # ── Tài khoản Google không có mật khẩu ─────────────────────────────────
    def test_password_login_on_google_account(self):
        self.google()
        response = self.client.post("/api/auth/login", json={"email": "be.na@gmail.com", "password": "Gi@cungduoc1"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "GOOGLE_ACCOUNT")

    def test_change_password_is_locked_for_google_accounts(self):
        user_id = self.google().json()["data"]["user_principal"]["id"]
        db = self.Session()
        self.current = load_user(db, user_id)
        db.close()
        status = self.client.get("/api/auth/change-password").json()["data"]
        self.assertTrue(status["locked"])
        self.assertEqual(status["locked_reason"], "GOOGLE_ACCOUNT")
        response = self.client.post("/api/auth/change-password/send-code", json={
            "current_password": "x", "new_password": "Matkhau@456", "confirm_password": "Matkhau@456",
        })
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"]["code"], "GOOGLE_ACCOUNT")
        self.assertEqual(self.client.post("/api/auth/change-password/resend").status_code, 403)

    def test_password_accounts_are_not_locked(self):
        db = self.Session()
        self.current = load_user(db, self.ids["student"])
        db.close()
        self.assertFalse(self.client.get("/api/auth/change-password").json()["data"]["locked"])


class AvatarDownloadTests(unittest.TestCase):
    def test_only_google_hosts_over_https(self):
        for url in ("http://lh3.googleusercontent.com/a/x", "https://evil.example/a.png", "https://googleusercontent.com.evil.io/x", ""):
            self.assertIsNone(download_google_avatar(url), url)


if __name__ == "__main__":
    unittest.main()
