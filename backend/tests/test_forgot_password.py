"""Quên mật khẩu: /api/auth/forgot-password/* (gửi mã → xác nhận mã → đặt mật khẩu mới → đăng nhập).

Chạy: venv\\Scripts\\python -m unittest tests.test_forgot_password   (trong thư mục backend)
"""
import re
import unittest
from datetime import datetime, timedelta
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller.forgot_password_controller import forgot_password_router
from app.core.database import get_db
from app.models.password_reset_code import PURPOSE_CHANGE, PURPOSE_RESET, PasswordResetCode
from app.models.user import User
from app.service import forgot_password_service as svc
from app.utils.auth import extract_all_claims
from app.utils.mailer import MailSendError
from app.utils.password import hash_password, verify_password
from tests.chat_fixtures import make_session_factory, seed_users

OLD_PASSWORD = "matkhau123"
NEW_PASSWORD = "matkhaumoi456"
STUDENT_EMAIL = "student@kidspeak.test"


class FakeClock:
    def __init__(self):
        self.now = datetime(2026, 12, 9, 3, 0, 0)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class ForgotPasswordApiTests(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        db = self.Session()
        self.ids = seed_users(db)
        for key in ("student", "expert", "locked_student"):
            db.get(User, self.ids[key]).password = hash_password(OLD_PASSWORD)
        google_user = db.get(User, self.ids["student2"])
        google_user.password = None
        google_user.google_id = "google-sub-1"
        db.commit()
        db.close()

        app = FastAPI()
        app.include_router(forgot_password_router, prefix="/api")

        def override_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        self.client = TestClient(app)
        self.addCleanup(self.Session.kw["bind"].dispose)

        self.clock = FakeClock()
        self.sent = []
        patches = [
            mock.patch.object(svc, "utcnow", self.clock),
            mock.patch.object(svc, "send_email", side_effect=self._fake_send),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        for limiter in (svc.email_cooldown_limiter, svc.email_hourly_limiter,
                        svc.ip_send_limiter, svc.ip_verify_limiter):
            limiter.reset()

    def _fake_send(self, to, subject, html, text):
        self.sent.append({"to": to, "subject": subject, "html": html, "text": text})

    def last_code(self) -> str:
        return re.search(r"\b(\d{6})\b", self.sent[-1]["text"]).group(1)

    def send_code(self, email=STUDENT_EMAIL):
        return self.client.post("/api/auth/forgot-password/send-code", json={"email": email})

    def verify(self, code, email=STUDENT_EMAIL):
        return self.client.post("/api/auth/forgot-password/verify", json={"email": email, "code": code})

    def reset(self, token, new=NEW_PASSWORD, confirm=None):
        return self.client.post("/api/auth/forgot-password/reset", json={
            "reset_token": token, "new_password": new, "confirm_password": confirm if confirm is not None else new,
        })

    def reset_token_for(self, email=STUDENT_EMAIL) -> str:
        self.assertEqual(self.send_code(email).status_code, 200)
        res = self.verify(self.last_code(), email)
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["data"]["reset_token"]

    def stored_password(self, key="student"):
        db = self.Session()
        try:
            return db.get(User, self.ids[key]).password
        finally:
            db.close()

    def code_rows(self) -> list[PasswordResetCode]:
        db = self.Session()
        try:
            return db.query(PasswordResetCode).order_by(PasswordResetCode.id).all()
        finally:
            db.close()

    # ── Bước 1: gửi mã ───────────────────────────────────────────────────────
    def test_send_code_emails_otp_and_never_returns_it(self):
        res = self.send_code("  Student@KidSpeak.test ")  # không phân biệt hoa thường, bỏ khoảng trắng
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual((data["expires_in"], data["resend_after"]), (300, 60))
        self.assertEqual(data["email"], "st*****@kidspeak.test")

        self.assertEqual(len(self.sent), 1)
        mail = self.sent[0]
        self.assertEqual(mail["to"], STUDENT_EMAIL)
        self.assertEqual(mail["subject"], "Mã khôi phục mật khẩu KidSpeak")
        code = self.last_code()
        self.assertIn(code, mail["html"])
        self.assertNotIn(code, res.text)

        row = self.code_rows()[0]
        self.assertEqual(row.purpose, PURPOSE_RESET)
        self.assertNotEqual(row.code_hash, code)
        self.assertIsNone(row.new_password_hash)
        self.assertEqual(row.expires_at, self.clock.now + timedelta(minutes=5))
        self.assertTrue(verify_password(OLD_PASSWORD, self.stored_password()))

    def test_unknown_google_and_locked_emails_are_rejected_clearly(self):
        cases = {
            "khongco@kidspeak.test": (404, "EMAIL_NOT_FOUND", "chưa được đăng ký"),
            "student2@kidspeak.test": (400, "GOOGLE_ACCOUNT", "Đăng nhập với Google"),
            "locked_student@kidspeak.test": (400, "ACCOUNT_LOCKED", "đã bị khóa"),
        }
        for email, (status, code, text) in cases.items():
            res = self.send_code(email)
            self.assertEqual(res.status_code, status, res.text)
            self.assertEqual(res.json()["code"], code)
            self.assertIn(text, res.json()["message"])
        self.assertEqual(self.sent, [])
        self.assertEqual(self.code_rows(), [])

    def test_resend_cooldown_and_hourly_limit(self):
        self.send_code()
        res = self.send_code()
        self.assertEqual(res.status_code, 429)
        self.assertEqual(res.json()["code"], "RESEND_TOO_SOON")
        self.assertEqual(res.headers["Retry-After"], str(res.json()["retry_after"]))
        for _ in range(4):
            self.clock.advance(seconds=61)
            svc.email_cooldown_limiter.reset()
            self.assertEqual(self.send_code().status_code, 200)
        svc.email_cooldown_limiter.reset()
        self.assertEqual(self.send_code().json()["code"], "SEND_LIMIT_REACHED")
        self.assertEqual(len(self.sent), 5)

    def test_ip_limit_counts_unknown_emails_too(self):
        for i in range(20):
            self.send_code(f"khongco{i}@kidspeak.test")
        res = self.send_code()
        self.assertEqual(res.status_code, 429)
        self.assertEqual(res.json()["code"], "TOO_MANY_REQUESTS")

    def test_new_code_invalidates_previous_one(self):
        self.send_code()
        first = self.last_code()
        svc.email_cooldown_limiter.reset()
        self.send_code()
        second = self.last_code()
        if first == second:
            self.skipTest("Hai mã ngẫu nhiên trùng nhau")
        self.assertEqual(self.verify(first).json()["code"], "CODE_INVALID")
        self.assertEqual(self.verify(second).status_code, 200)

    def test_mail_failure_returns_503_and_saves_nothing(self):
        with mock.patch.object(svc, "send_email", side_effect=MailSendError("Không gửi được email.")):
            res = self.send_code()
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.json()["code"], "MAIL_SEND_FAILED")
        self.assertEqual(self.code_rows(), [])

    # ── Bước 2: xác nhận mã ──────────────────────────────────────────────────
    def test_wrong_code_counts_attempts_then_cancels(self):
        self.send_code()
        code = self.last_code()
        wrong = "000000" if code != "000000" else "111111"
        for left in (4, 3, 2, 1):
            res = self.verify(wrong)
            self.assertEqual(res.status_code, 400)
            self.assertEqual((res.json()["code"], res.json()["attempts_left"]), ("CODE_INVALID", left))
        self.assertEqual(self.verify(wrong).json()["code"], "TOO_MANY_ATTEMPTS")
        self.assertEqual(self.verify(code).json()["code"], "CODE_INVALID")  # mã đã bị hủy

    def test_expired_code_and_bad_format(self):
        self.send_code()
        self.assertEqual(self.verify("12ab").json()["code"], "INVALID_CODE_FORMAT")
        self.clock.advance(minutes=5, seconds=1)
        self.assertEqual(self.verify(self.last_code()).json()["code"], "CODE_INVALID")

    def test_code_for_unknown_email_is_rejected(self):
        res = self.verify("123456", "khongco@kidspeak.test")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["code"], "CODE_INVALID")

    def test_change_password_code_cannot_be_used_here(self):
        # Mã đổi mật khẩu (purpose=change) đang chờ không ảnh hưởng luồng quên mật khẩu.
        db = self.Session()
        db.add(PasswordResetCode(
            user_id=self.ids["student"], purpose=PURPOSE_CHANGE, code_hash="x" * 64,
            new_password_hash=hash_password("khac12345"), expires_at=self.clock.now + timedelta(minutes=5),
            attempts=0, created_at=self.clock.now,
        ))
        db.commit()
        db.close()
        self.assertEqual(self.verify("123456").json()["code"], "CODE_INVALID")
        token = self.reset_token_for()
        self.assertEqual(self.reset(token).status_code, 200)

    # ── Bước 3: đặt mật khẩu mới ─────────────────────────────────────────────
    def test_full_flow_resets_password_and_logs_in(self):
        token = self.reset_token_for()
        self.assertNotIn(token, " ".join(m["text"] for m in self.sent))
        res = self.reset(token)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual(data["user_principal"]["role_name"], "STUDENT")
        self.assertEqual(data["user_principal"]["email"], STUDENT_EMAIL)
        self.assertIsNone(data["notice_code"])
        self.assertEqual(extract_all_claims(data["access_token"])["sub"], str(self.ids["student"]))

        self.assertTrue(verify_password(NEW_PASSWORD, self.stored_password()))
        self.assertEqual(self.code_rows(), [])
        self.assertEqual(self.sent[-1]["subject"], "Mật khẩu của bạn vừa được thay đổi")

        db = self.Session()
        self.assertEqual(db.get(User, self.ids["student"]).password_changed_at, self.clock.now)
        db.close()

        # Phiếu chỉ dùng một lần.
        again = self.reset(token, "matkhaukhac789")
        self.assertEqual(again.json()["code"], "RESET_SESSION_EXPIRED")

    def test_expert_gets_expert_session(self):
        token = self.reset_token_for("expert@kidspeak.test")
        data = self.reset(token).json()["data"]
        self.assertEqual(data["user_principal"]["role_name"], "EXPERT")

    def test_invalid_new_password_keeps_token_usable(self):
        token = self.reset_token_for()
        res = self.reset(token, "ngan1")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["code"], "INVALID_NEW_PASSWORD")
        mismatch = self.reset(token, NEW_PASSWORD, "khongkhop999")
        self.assertEqual(mismatch.json()["message"], "Mật khẩu nhập lại không khớp.")
        self.assertTrue(verify_password(OLD_PASSWORD, self.stored_password()))
        self.assertEqual(self.reset(token).status_code, 200)

    def test_reset_token_expires(self):
        token = self.reset_token_for()
        self.clock.advance(minutes=10, seconds=1)
        self.assertEqual(self.reset(token).json()["code"], "RESET_SESSION_EXPIRED")
        self.assertEqual(self.reset("token-bịa").json()["code"], "RESET_SESSION_EXPIRED")

    def test_maintenance_resets_password_without_logging_in(self):
        token = self.reset_token_for()
        blocked = {"status": 503, "code": "SYSTEM_MAINTENANCE", "message": "Đang bảo trì.", "until": None}
        with mock.patch.object(svc.system_settings_service, "login_blocked", return_value=blocked):
            res = self.reset(token)
        data = res.json()["data"]
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(data["access_token"])
        self.assertIsNone(data["user_principal"])
        self.assertEqual((data["notice_code"], data["notice"]), ("SYSTEM_MAINTENANCE", "Đang bảo trì."))
        self.assertTrue(verify_password(NEW_PASSWORD, self.stored_password()))


if __name__ == "__main__":
    unittest.main()
