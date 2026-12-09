"""Đổi mật khẩu có xác nhận OTP qua email: /api/auth/change-password/*.

Chạy: venv\\Scripts\\python -m unittest tests.test_change_password   (trong thư mục backend)
"""
import re
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.change_password_controller import change_password_router
from app.core.database import get_db
from app.core.security import get_current_user, resolve_current_user
from app.models.password_reset_code import PasswordResetCode
from app.models.user import User
from app.service import change_password_service as svc
from app.utils.auth import generate_token
from app.utils.mailer import MailSendError
from app.utils.password import hash_password, verify_password
from tests.chat_fixtures import load_user, make_session_factory, seed_users

OLD_PASSWORD = "matkhau123"
NEW_PASSWORD = "matkhaumoi456"


class FakeClock:
    def __init__(self):
        self.now = datetime(2026, 12, 9, 3, 0, 0)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class ChangePasswordApiTests(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        db = self.Session()
        self.ids = seed_users(db)
        user = db.get(User, self.ids["student"])
        user.password = hash_password(OLD_PASSWORD)
        db.commit()
        self.user = load_user(db, self.ids["student"])
        db.close()

        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.user
            return await call_next(request)

        app.include_router(change_password_router, prefix="/api")

        def override_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.user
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
        svc.wrong_password_limiter.reset()

    def _fake_send(self, to, subject, html, text):
        self.sent.append({"to": to, "subject": subject, "html": html, "text": text})

    def last_code(self) -> str:
        return re.search(r"\b(\d{6})\b", self.sent[-1]["text"]).group(1)

    def send_code(self, **overrides):
        body = {"current_password": OLD_PASSWORD, "new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
        body.update(overrides)
        return self.client.post("/api/auth/change-password/send-code", json=body)

    def verify(self, code):
        return self.client.post("/api/auth/change-password/verify", json={"code": code})

    def stored_password(self) -> str:
        db = self.Session()
        try:
            return db.get(User, self.ids["student"]).password
        finally:
            db.close()

    def code_rows(self) -> list[PasswordResetCode]:
        db = self.Session()
        try:
            return db.query(PasswordResetCode).order_by(PasswordResetCode.id).all()
        finally:
            db.close()

    # ── Bước 1 ───────────────────────────────────────────────────────────────
    def test_send_code_emails_otp_and_never_returns_it(self):
        res = self.send_code()
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual((data["code_active"], data["expires_in"], data["resend_after"]), (True, 300, 60))
        self.assertEqual(data["sends_left"], 4)

        self.assertEqual(len(self.sent), 1)
        mail = self.sent[0]
        self.assertEqual(mail["to"], "student@kidspeak.test")
        self.assertEqual(mail["subject"], "Mã xác nhận đổi mật khẩu")
        code = self.last_code()
        self.assertIn(code, mail["html"])
        self.assertIn("Học sinh An", mail["html"])
        self.assertIn("5 phút", mail["text"])
        self.assertIn("Nếu bạn không yêu cầu đổi mật khẩu", mail["text"])
        self.assertNotIn(code, res.text)

        row = self.code_rows()[0]
        self.assertNotEqual(row.code_hash, code)
        self.assertEqual(row.attempts, 0)
        self.assertEqual(row.expires_at, self.clock.now + timedelta(minutes=5))
        self.assertTrue(verify_password(OLD_PASSWORD, self.stored_password()))  # chưa đổi khi chưa xác nhận

    def test_wrong_current_password(self):
        res = self.send_code(current_password="sai-mat-khau1")
        self.assertEqual(res.status_code, 400)  # không phải 401: client coi 401 là hết phiên
        self.assertEqual(res.json()["detail"]["code"], "WRONG_CURRENT_PASSWORD")
        self.assertEqual(self.sent, [])

    def test_wrong_current_password_is_rate_limited(self):
        for _ in range(5):
            self.send_code(current_password="sai-mat-khau1")
        res = self.send_code()  # đúng mật khẩu nhưng đang bị khóa tạm
        self.assertEqual(res.status_code, 429)
        self.assertEqual(res.json()["detail"]["code"], "TOO_MANY_WRONG_PASSWORDS")

    def test_new_password_rules(self):
        cases = {
            "ngan1": "ít nhất 8 ký tự",
            "chiconchu": "cả chữ và số",
            "12345678": "cả chữ và số",
            OLD_PASSWORD: "khác mật khẩu hiện tại",
        }
        for new_password, expected in cases.items():
            with self.subTest(new_password=new_password):
                res = self.send_code(new_password=new_password, confirm_password=new_password)
                self.assertEqual(res.status_code, 400)
                self.assertIn(expected, res.json()["detail"]["message"])
        res = self.send_code(confirm_password="khacnhau999")
        self.assertIn("không khớp", res.json()["detail"]["message"])
        self.assertEqual(self.sent, [])

    def test_mail_failure_is_friendly_and_not_counted(self):
        with mock.patch.object(svc, "send_email", side_effect=MailSendError("Không gửi được email lúc này.")):
            res = self.send_code()
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.json()["detail"], {"code": "MAIL_SEND_FAILED", "message": "Không gửi được email lúc này."})
        self.assertEqual(self.code_rows(), [])
        self.assertEqual(self.send_code().status_code, 200)  # không bị tính cooldown

    # ── Bước 2 ───────────────────────────────────────────────────────────────
    def test_correct_code_changes_password_and_logs_out_other_sessions(self):
        db = self.Session()
        user = db.get(User, self.ids["student"])
        old_token = generate_token({"sub": str(user.id), "email": user.email, "role": "STUDENT"})
        db.close()

        self.send_code()
        self.clock.advance(seconds=2)
        res = self.verify(self.last_code())
        self.assertEqual(res.status_code, 200, res.text)
        new_token = res.json()["data"]["access_token"]

        self.assertTrue(verify_password(NEW_PASSWORD, self.stored_password()))
        self.assertEqual(self.code_rows(), [])
        self.assertEqual(self.sent[-1]["subject"], "Mật khẩu của bạn vừa được thay đổi")

        db = self.Session()
        try:
            user = db.get(User, self.ids["student"])
            # Đặt mốc đổi mật khẩu sau thời điểm cấp token cũ (token cũ có iat = giờ thật lúc test chạy).
            user.password_changed_at = datetime.now(timezone.utc).replace(tzinfo=None).replace(microsecond=0) + timedelta(seconds=1)
            db.commit()
            with self.assertRaises(Exception) as ctx:
                resolve_current_user(old_token, db)
            self.assertEqual(ctx.exception.status_code, 401)
        finally:
            db.close()
        self.assertTrue(new_token)

    def test_new_token_issued_at_change_is_accepted(self):
        db = self.Session()
        try:
            user = db.get(User, self.ids["student"])
            user.password_changed_at = datetime.now(timezone.utc).replace(tzinfo=None).replace(microsecond=0)
            db.commit()
            token = generate_token({"sub": str(user.id), "email": user.email, "role": "STUDENT"})
            self.assertEqual(resolve_current_user(token, db).id, user.id)
        finally:
            db.close()

    def test_wrong_code_counts_attempts_and_cancels_after_five(self):
        self.send_code()
        code = self.last_code()
        wrong = "000000" if code != "000000" else "111111"
        for left in (4, 3, 2, 1):
            res = self.verify(wrong)
            self.assertEqual(res.json()["detail"]["code"], "CODE_INVALID")
            self.assertEqual(res.json()["detail"]["attempts_left"], left)
        res = self.verify(wrong)
        self.assertEqual(res.json()["detail"]["code"], "TOO_MANY_ATTEMPTS")
        res = self.verify(code)  # mã đúng nhưng đã bị hủy
        self.assertEqual(res.json()["detail"]["code"], "CODE_NOT_FOUND")
        self.assertTrue(verify_password(OLD_PASSWORD, self.stored_password()))

    def test_expired_code(self):
        self.send_code()
        self.clock.advance(minutes=5, seconds=1)
        res = self.verify(self.last_code())
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["detail"]["code"], "CODE_EXPIRED")
        self.assertEqual(self.client.post("/api/auth/change-password/resend").status_code, 200)

    def test_code_format(self):
        self.send_code()
        for code in ("12345", "abcdef", "１２３４５６"):
            with self.subTest(code=code):
                self.assertEqual(self.verify(code).json()["detail"]["code"], "INVALID_CODE_FORMAT")
        self.assertEqual(self.code_rows()[0].attempts, 0)

    # ── Gửi lại mã ───────────────────────────────────────────────────────────
    def test_resend_cooldown_and_new_code_invalidates_old(self):
        self.send_code()
        first = self.last_code()
        res = self.client.post("/api/auth/change-password/resend")
        self.assertEqual(res.status_code, 429)
        self.assertEqual(res.json()["detail"]["code"], "RESEND_TOO_SOON")
        self.assertEqual(res.json()["detail"]["retry_after"], 60)
        self.assertEqual(res.headers["retry-after"], "60")

        self.clock.advance(seconds=60)
        self.assertEqual(self.client.post("/api/auth/change-password/resend").status_code, 200)
        second = self.last_code()
        if first != second:
            self.assertEqual(self.verify(first).json()["detail"]["code"], "CODE_INVALID")
        self.assertEqual(self.verify(second).status_code, 200)
        self.assertTrue(verify_password(NEW_PASSWORD, self.stored_password()))

    def test_send_code_also_respects_cooldown(self):
        self.send_code()
        self.assertEqual(self.send_code().json()["detail"]["code"], "RESEND_TOO_SOON")

    def test_at_most_five_sends_per_hour(self):
        self.send_code()
        for _ in range(4):
            self.clock.advance(seconds=61)
            self.assertEqual(self.client.post("/api/auth/change-password/resend").status_code, 200)
        self.clock.advance(seconds=61)
        res = self.client.post("/api/auth/change-password/resend")
        self.assertEqual(res.status_code, 429)
        detail = res.json()["detail"]
        self.assertEqual(detail["code"], "SEND_LIMIT_REACHED")
        self.assertEqual(detail["retry_after"], 3600 - 5 * 61)
        self.assertEqual(len(self.sent), 5)

        self.clock.advance(seconds=detail["retry_after"])
        self.assertEqual(self.client.post("/api/auth/change-password/resend").status_code, 200)

    def test_resend_without_pending_request(self):
        res = self.client.post("/api/auth/change-password/resend")
        self.assertEqual(res.json()["detail"]["code"], "CHANGE_PASSWORD_RESTART")

    def test_status(self):
        data = self.client.get("/api/auth/change-password").json()["data"]
        self.assertEqual((data["pending"], data["code_active"], data["resend_after"]), (False, False, 0))
        self.assertEqual(data["email"], "st*****@kidspeak.test")
        self.send_code()
        self.clock.advance(seconds=20)
        data = self.client.get("/api/auth/change-password").json()["data"]
        self.assertEqual((data["pending"], data["expires_in"], data["resend_after"]), (True, 280, 40))


class MailerTests(unittest.TestCase):
    def test_message_is_utf8_multipart_with_text_and_html(self):
        from app.utils import mailer

        with mock.patch.object(mailer.settings, "gmail_user", "kidspeak@gmail.com", create=True):
            message = mailer.build_message("a@b.vn", "Mã xác nhận đổi mật khẩu", "<p>Xin chào</p>", "Xin chào")
        self.assertEqual(message.get_content_subtype(), "alternative")
        parts = message.get_payload()
        self.assertEqual([p.get_content_type() for p in parts], ["text/plain", "text/html"])
        self.assertEqual(parts[0].get_content_charset(), "utf-8")
        self.assertEqual(parts[0].get_payload(decode=True).decode("utf-8"), "Xin chào")

    def test_auth_error_becomes_friendly_error(self):
        import smtplib

        from app.utils import mailer

        smtp = mock.MagicMock()
        smtp.__enter__.return_value.login.side_effect = smtplib.SMTPAuthenticationError(535, b"bad")
        with mock.patch.object(mailer.settings, "gmail_user", "kidspeak@gmail.com", create=True), \
                mock.patch.object(mailer.settings, "gmail_app_password", "abcd efgh ijkl mnop", create=True), \
                mock.patch.object(mailer.smtplib, "SMTP", return_value=smtp):
            with self.assertRaises(MailSendError) as ctx:
                mailer.send_email("a@b.vn", "Tiêu đề", "<p>x</p>", "x")
        self.assertIn("Không gửi được email", str(ctx.exception))
        smtp.__enter__.return_value.login.assert_called_once_with("kidspeak@gmail.com", "abcdefghijklmnop")


if __name__ == "__main__":
    unittest.main()
