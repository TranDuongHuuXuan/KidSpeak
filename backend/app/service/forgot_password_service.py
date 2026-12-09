"""Quên mật khẩu: khôi phục bằng mã OTP gửi qua email (không cần đăng nhập).

Luồng:
1. send_code(email): kiểm tra email trong hệ thống rồi báo rõ từng trường hợp:
   - Không có tài khoản → 404 EMAIL_NOT_FOUND.
   - Tài khoản tạo bằng Google → 400 GOOGLE_ACCOUNT (không có mật khẩu để khôi phục).
   - Tài khoản bị khóa → 400 ACCOUNT_LOCKED.
   - Tài khoản mật khẩu đang hoạt động → gửi mã 6 số (hạn 5 phút), mã cũ mất hiệu lực.
   Giới hạn: 20 lần / giờ cho mỗi IP (làm chậm việc dò email), 60 giây / lần và 5 lần / giờ cho mỗi email.
2. verify(email, code): mã đúng & còn hạn → cấp phiếu đặt lại mật khẩu (chuỗi ngẫu nhiên, dùng một lần,
   hạn 10 phút; DB chỉ lưu HMAC). Sai → tăng attempts; sai 5 lần thì hủy mã.
3. reset(phiếu, mật khẩu mới): đổi mật khẩu, xóa mọi mã của tài khoản, đăng xuất mọi phiên cũ
   (password_changed_at), gửi email thông báo và trả token đăng nhập để vào thẳng trang chủ theo vai trò.

Mã OTP và phiếu không bao giờ được ghi ra log; mã OTP không bao giờ trả về client.
"""
import hashlib
import hmac
import logging
import math
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config.config import settings
from app.core.rate_limiter import RateLimiter
from app.core.security import normalize_role_name
from app.models.password_reset_code import PURPOSE_RESET, PasswordResetCode
from app.models.user import User
from app.service.change_password_emails import password_changed_email, reset_otp_email
from app.service.change_password_service import (
    CODE_TTL,
    MAX_ATTEMPTS,
    MAX_SENDS_PER_WINDOW,
    OTP_LENGTH,
    RESEND_COOLDOWN,
    SEND_WINDOW,
    generate_otp,
    mask_email,
    password_problem,
)
from app.service.system_settings_service import system_settings_service
from app.utils.auth import generate_token
from app.utils.mailer import MailSendError, send_email
from app.utils.password import hash_password

logger = logging.getLogger("kidspeak.forgot_password")

RESET_TOKEN_TTL = timedelta(minutes=10)
LOGIN_ROLES = {"STUDENT", "EXPERT", "ADMIN"}

# Giới hạn trong RAM (theo email và theo IP).
email_cooldown_limiter = RateLimiter(limit=1, window_seconds=RESEND_COOLDOWN.total_seconds())
email_hourly_limiter = RateLimiter(limit=MAX_SENDS_PER_WINDOW, window_seconds=SEND_WINDOW.total_seconds())
ip_send_limiter = RateLimiter(limit=20, window_seconds=60 * 60)
# Chặn dò mã hàng loạt từ một IP (mỗi mã đã có giới hạn 5 lần nhập sai).
ip_verify_limiter = RateLimiter(limit=30, window_seconds=15 * 60)

INVALID_CODE_MESSAGE = "Mã xác nhận không đúng hoặc đã hết hạn. Vui lòng kiểm tra lại hoặc bấm \"Gửi lại mã\"."
RESET_EXPIRED_MESSAGE = "Phiên đặt lại mật khẩu đã hết hạn. Vui lòng bấm \"Quên mật khẩu?\" và làm lại."


class ForgotPasswordError(Exception):
    def __init__(self, status_code: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = extra


def utcnow() -> datetime:
    """Giờ UTC dạng naive, cùng kiểu với các cột DateTime trong DB. Test có thể thay hàm này."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _hmac(message: str) -> str:
    return hmac.new(settings.secret_key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def hash_reset_code(user_id: int, code: str) -> str:
    # Tiền tố khác với mã đổi mật khẩu: mã của luồng này không dùng được cho luồng kia.
    return _hmac(f"forgot-password:{user_id}:{code}")


def hash_reset_token(token: str) -> str:
    return _hmac(f"forgot-password-token:{token}")


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _seconds(delta: timedelta) -> int:
    return max(0, math.ceil(delta.total_seconds()))


def _is_google_account(user: User) -> bool:
    return bool(getattr(user, "google_id", None)) or not user.password


class ForgotPasswordService:
    # ── Truy vấn ─────────────────────────────────────────────────────────────
    @staticmethod
    def _find_user(db: Session, email: str) -> User | None:
        return db.query(User).filter(func.lower(User.email) == email).first()

    @staticmethod
    def _reset_rows(db: Session, user_id: int):
        return db.query(PasswordResetCode).filter(
            PasswordResetCode.user_id == user_id, PasswordResetCode.purpose == PURPOSE_RESET,
        )

    # ── Bước 1: gửi mã ───────────────────────────────────────────────────────
    @classmethod
    def send_code(cls, db: Session, email: str, client_key: str = "") -> dict:
        email = normalize_email(email)
        cls._check_ip_limit(client_key)

        user = cls._find_user(db, email)
        if user is None:
            raise ForgotPasswordError(
                404, "EMAIL_NOT_FOUND", "Email này chưa được đăng ký tài khoản KidSpeak. Vui lòng kiểm tra lại.",
            )
        if _is_google_account(user):
            raise ForgotPasswordError(
                400, "GOOGLE_ACCOUNT",
                "Tài khoản này được tạo bằng Google nên không dùng mật khẩu. Vui lòng bấm «Đăng nhập với Google».",
            )
        if not user.is_active:
            raise ForgotPasswordError(
                400, "ACCOUNT_LOCKED",
                "Tài khoản này đã bị khóa. Vui lòng liên hệ bộ phận hỗ trợ để được giải quyết.",
            )

        cls._check_email_limits(email)
        cls._issue_code(db, user)
        return {
            "email": mask_email(email),
            "expires_in": _seconds(CODE_TTL),
            "resend_after": _seconds(RESEND_COOLDOWN),
        }

    @staticmethod
    def _check_ip_limit(client_key: str) -> None:
        blocked = ip_send_limiter.check(client_key or "unknown")
        if blocked is not None:
            raise ForgotPasswordError(
                429, "TOO_MANY_REQUESTS",
                f"Có quá nhiều yêu cầu khôi phục mật khẩu. Vui lòng thử lại sau {math.ceil(blocked / 60)} phút.",
                retry_after=math.ceil(blocked),
            )

    @staticmethod
    def _check_email_limits(email: str) -> None:
        cooldown = email_cooldown_limiter.retry_after(email)
        hourly = email_hourly_limiter.retry_after(email)
        if hourly is not None:
            raise ForgotPasswordError(
                429, "SEND_LIMIT_REACHED",
                f"Bạn đã yêu cầu mã {MAX_SENDS_PER_WINDOW} lần trong 1 giờ. "
                f"Vui lòng thử lại sau {math.ceil(hourly / 60)} phút.",
                retry_after=math.ceil(hourly),
            )
        if cooldown is not None:
            wait = math.ceil(cooldown)
            raise ForgotPasswordError(
                429, "RESEND_TOO_SOON", f"Vui lòng đợi {wait} giây trước khi gửi lại mã.", retry_after=wait,
            )
        email_cooldown_limiter.check(email)
        email_hourly_limiter.check(email)

    @classmethod
    def _issue_code(cls, db: Session, user: User) -> None:
        """Hủy mã cũ, tạo mã mới và gửi email. Gửi mail lỗi → không lưu gì."""
        now = utcnow()
        # Giới hạn theo DB (vẫn đúng khi máy chủ khởi động lại và RAM bị xóa).
        sent = cls._reset_rows(db, user.id).filter(PasswordResetCode.created_at > now - SEND_WINDOW).count()
        if sent >= MAX_SENDS_PER_WINDOW:
            raise ForgotPasswordError(
                429, "SEND_LIMIT_REACHED",
                f"Bạn đã yêu cầu mã {MAX_SENDS_PER_WINDOW} lần trong 1 giờ. Vui lòng thử lại sau.",
            )

        code = generate_otp()
        try:
            cls._reset_rows(db, user.id).filter(PasswordResetCode.invalidated_at.is_(None)).update(
                {PasswordResetCode.invalidated_at: now}, synchronize_session=False,
            )
            cls._reset_rows(db, user.id).filter(PasswordResetCode.created_at < now - timedelta(days=1)).delete(
                synchronize_session=False,
            )
            db.add(PasswordResetCode(
                user_id=user.id,
                purpose=PURPOSE_RESET,
                code_hash=hash_reset_code(user.id, code),
                new_password_hash=None,
                expires_at=now + CODE_TTL,
                attempts=0,
                created_at=now,
            ))
            db.flush()
            subject, html, text = reset_otp_email(user.full_name or "", code, int(CODE_TTL.total_seconds() // 60))
            send_email(user.email, subject, html, text)
            db.commit()
        except MailSendError as error:
            db.rollback()
            raise ForgotPasswordError(503, "MAIL_SEND_FAILED", str(error)) from None
        except Exception:
            db.rollback()
            raise
        logger.info("Forgot-password code sent for user id=%s", user.id)

    # ── Bước 2: xác nhận mã → phiếu đặt lại mật khẩu ────────────────────────
    @classmethod
    def verify(cls, db: Session, email: str, code: str, client_key: str = "") -> dict:
        code = (code or "").strip()
        if len(code) != OTP_LENGTH or not code.isascii() or not code.isdigit():
            raise ForgotPasswordError(400, "INVALID_CODE_FORMAT", f"Mã xác nhận gồm {OTP_LENGTH} chữ số.")
        blocked = ip_verify_limiter.check(client_key or "unknown")
        if blocked is not None:
            raise ForgotPasswordError(
                429, "TOO_MANY_REQUESTS",
                f"Bạn đã thử quá nhiều lần. Vui lòng thử lại sau {math.ceil(blocked / 60)} phút.",
                retry_after=math.ceil(blocked),
            )

        now = utcnow()
        user = cls._find_user(db, normalize_email(email))
        row = None
        if user is not None and user.is_active and not _is_google_account(user):
            row = (
                cls._reset_rows(db, user.id)
                .filter(PasswordResetCode.invalidated_at.is_(None), PasswordResetCode.verified_at.is_(None))
                .with_for_update()
                .order_by(PasswordResetCode.created_at.desc(), PasswordResetCode.id.desc())
                .first()
            )
        if row is None or row.expires_at <= now:
            db.rollback()
            raise ForgotPasswordError(400, "CODE_INVALID", INVALID_CODE_MESSAGE)

        if not hmac.compare_digest(row.code_hash, hash_reset_code(user.id, code)):
            row.attempts = (row.attempts or 0) + 1
            attempts_left = MAX_ATTEMPTS - row.attempts
            if attempts_left <= 0:
                row.invalidated_at = now
            db.commit()
            if attempts_left <= 0:
                raise ForgotPasswordError(
                    400, "TOO_MANY_ATTEMPTS",
                    f"Bạn đã nhập sai mã {MAX_ATTEMPTS} lần nên mã đã bị hủy. Vui lòng bấm \"Gửi lại mã\".",
                )
            raise ForgotPasswordError(
                400, "CODE_INVALID", f"Mã xác nhận không đúng. Bạn còn {attempts_left} lần thử.",
                attempts_left=attempts_left,
            )

        token = secrets.token_urlsafe(32)
        row.verified_at = now
        row.reset_token_hash = hash_reset_token(token)
        row.expires_at = now + RESET_TOKEN_TTL
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        logger.info("Forgot-password code verified for user id=%s", user.id)
        return {"reset_token": token, "expires_in": _seconds(RESET_TOKEN_TTL)}

    # ── Bước 3: đặt mật khẩu mới ─────────────────────────────────────────────
    @classmethod
    def reset(cls, db: Session, reset_token: str, new_password: str, confirm_password: str) -> dict:
        now = utcnow()
        row = None
        if reset_token:
            row = (
                db.query(PasswordResetCode)
                .filter(
                    PasswordResetCode.purpose == PURPOSE_RESET,
                    PasswordResetCode.reset_token_hash == hash_reset_token(reset_token),
                    PasswordResetCode.verified_at.isnot(None),
                    PasswordResetCode.invalidated_at.is_(None),
                )
                .with_for_update()
                .first()
            )
        user = db.get(User, row.user_id) if row is not None else None
        if row is None or row.expires_at <= now or user is None or _is_google_account(user):
            db.rollback()
            raise ForgotPasswordError(400, "RESET_SESSION_EXPIRED", RESET_EXPIRED_MESSAGE)
        if not user.is_active:
            db.rollback()
            raise ForgotPasswordError(
                403, "ACCOUNT_DISABLED",
                "Tài khoản của bạn đã bị khóa. Vui lòng liên hệ bộ phận hỗ trợ để được giải quyết.",
            )

        config = system_settings_service.safe_config(db)
        problem = password_problem(
            "", new_password, confirm_password, system_settings_service.password_min_length(config),
        )
        if problem:
            db.rollback()
            raise ForgotPasswordError(400, "INVALID_NEW_PASSWORD", problem)

        changed_at = now.replace(microsecond=0)
        user.password = hash_password(new_password)
        user.password_changed_at = changed_at
        # Xóa mọi mã (cả đổi mật khẩu đang chờ) → phiếu chỉ dùng được một lần.
        db.query(PasswordResetCode).filter(PasswordResetCode.user_id == user.id).delete(synchronize_session=False)
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        logger.info("Password reset via email for user id=%s", user.id)

        subject, html, text = password_changed_email(user.full_name or "", changed_at)
        try:
            send_email(user.email, subject, html, text)
        except MailSendError:
            logger.warning("Password reset for user id=%s but the notification email failed.", user.id)

        # Đăng nhập luôn (trừ khi hệ thống đang bảo trì với vai trò này).
        role_name = normalize_role_name(user.role.name if user.role else None)
        blocked = system_settings_service.login_blocked(config, role_name) if role_name in LOGIN_ROLES else None
        access_token = None
        if role_name in LOGIN_ROLES and not blocked:
            access_token = generate_token(
                data={"sub": str(user.id), "email": user.email, "role": role_name},
                exprices_delta=system_settings_service.session_minutes(config),
            )
        return {"user": user, "role_name": role_name, "access_token": access_token, "blocked": blocked}


forgot_password_service = ForgotPasswordService()
