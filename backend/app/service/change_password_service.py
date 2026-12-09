"""Đổi mật khẩu có xác nhận bằng mã OTP gửi qua email.

Luồng:
1. send_code: kiểm tra mật khẩu hiện tại + mật khẩu mới → lưu mật khẩu mới (đã băm) cùng mã OTP
   (đã băm, hạn 5 phút, attempts = 0) → gửi mã qua email.
2. verify: mã đúng & còn hạn → cập nhật mật khẩu, xóa mã, đăng xuất phiên khác, gửi email thông báo.
   Sai → tăng attempts; sai đủ MAX_ATTEMPTS lần thì hủy mã.
3. resend: gửi mã mới cho mật khẩu mới đang chờ (mã cũ mất hiệu lực); cách nhau ≥ 60 giây,
   tối đa 5 lần gửi / giờ / tài khoản (đếm cả lần gửi ở bước 1).

Mã OTP không bao giờ được trả về client hay ghi ra log.
"""
import hashlib
import hmac
import logging
import math
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config.config import settings
from app.core.rate_limiter import RateLimiter
from app.core.security import normalize_role_name
from app.models.password_reset_code import PURPOSE_CHANGE, PasswordResetCode
from app.models.user import User
from app.service.change_password_emails import otp_email, password_changed_email
from app.service.system_settings_service import system_settings_service
from app.utils.auth import generate_token
from app.utils.mailer import MailSendError, send_email
from app.utils.password import hash_password, verify_password

logger = logging.getLogger("kidspeak.change_password")

OTP_LENGTH = 6
CODE_TTL = timedelta(minutes=5)
RESEND_COOLDOWN = timedelta(seconds=60)
SEND_WINDOW = timedelta(hours=1)
MAX_SENDS_PER_WINDOW = 5
MAX_ATTEMPTS = 5
# Sau lần gửi gần nhất bao lâu thì còn "Gửi lại mã" được mà không phải nhập lại mật khẩu.
PENDING_TTL = SEND_WINDOW
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_BYTES = 72  # giới hạn của bcrypt

# Chặn dò mật khẩu hiện tại qua bước gửi mã: sai 5 lần / 15 phút thì tạm khóa.
wrong_password_limiter = RateLimiter(limit=5, window_seconds=15 * 60)


class ChangePasswordError(Exception):
    def __init__(self, status_code: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = extra


def utcnow() -> datetime:
    """Giờ UTC dạng naive, cùng kiểu với các cột DateTime trong DB. Test có thể thay hàm này."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def generate_otp() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(OTP_LENGTH))


def hash_code(user_id: int, code: str) -> str:
    """HMAC-SHA256 khóa bằng SECRET_KEY: lộ DB mà không có khóa thì không dò ra mã."""
    message = f"change-password:{user_id}:{code}".encode("utf-8")
    return hmac.new(settings.secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return email
    visible = local[:2] if len(local) > 3 else local[:1]
    return f"{visible}{'*' * max(3, len(local) - len(visible))}@{domain}"


def password_problem(current: str, new: str, confirm: str, min_length: int = PASSWORD_MIN_LENGTH) -> str | None:
    """Lỗi đầu tiên của mật khẩu mới, hoặc None nếu hợp lệ (chưa so với mật khẩu đang lưu).

    min_length: độ dài tối thiểu do Admin cấu hình (không thấp hơn PASSWORD_MIN_LENGTH).
    """
    min_length = max(min_length, PASSWORD_MIN_LENGTH)
    if len(new) < min_length:
        return f"Mật khẩu mới cần có ít nhất {min_length} ký tự."
    if len(new.encode("utf-8")) > PASSWORD_MAX_BYTES:
        return "Mật khẩu mới quá dài (tối đa 72 ký tự không dấu)."
    if new != new.strip():
        return "Mật khẩu mới không được bắt đầu hoặc kết thúc bằng khoảng trắng."
    if not any(c.isalpha() for c in new) or not any(c.isdigit() for c in new):
        return "Mật khẩu mới cần có cả chữ và số."
    if new == current:
        return "Mật khẩu mới phải khác mật khẩu hiện tại."
    if new != confirm:
        return "Mật khẩu nhập lại không khớp."
    return None


def _seconds(delta: timedelta) -> int:
    return max(0, math.ceil(delta.total_seconds()))


class ChangePasswordService:
    # ── Truy vấn ─────────────────────────────────────────────────────────────
    @staticmethod
    def _rows_in_window(db: Session, user_id: int, now: datetime) -> list[PasswordResetCode]:
        return (
            db.query(PasswordResetCode)
            .filter(
                PasswordResetCode.user_id == user_id,
                PasswordResetCode.purpose == PURPOSE_CHANGE,
                PasswordResetCode.created_at > now - SEND_WINDOW,
            )
            .order_by(PasswordResetCode.created_at.asc(), PasswordResetCode.id.asc())
            .all()
        )

    @staticmethod
    def _active_code(db: Session, user_id: int, lock: bool = False) -> PasswordResetCode | None:
        query = db.query(PasswordResetCode).filter(
            PasswordResetCode.user_id == user_id,
            PasswordResetCode.purpose == PURPOSE_CHANGE,
            PasswordResetCode.invalidated_at.is_(None),
        )
        if lock:
            query = query.with_for_update()
        return query.order_by(PasswordResetCode.created_at.desc(), PasswordResetCode.id.desc()).first()

    @staticmethod
    def _resend_wait(rows: list[PasswordResetCode], now: datetime) -> int:
        """Số giây phải chờ trước lần gửi tiếp theo (cooldown 60 giây và giới hạn 5 lần / giờ)."""
        if not rows:
            return 0
        wait = _seconds(rows[-1].created_at + RESEND_COOLDOWN - now)
        if len(rows) >= MAX_SENDS_PER_WINDOW:
            # Lần gửi cũ nhất trong cửa sổ rơi ra ngoài thì có thêm một lượt.
            wait = max(wait, _seconds(rows[-MAX_SENDS_PER_WINDOW].created_at + SEND_WINDOW - now))
        return wait

    # ── Trạng thái ───────────────────────────────────────────────────────────
    @staticmethod
    def _ensure_password_account(user: User) -> None:
        """Tài khoản tạo bằng Google không có mật khẩu → khóa đổi / tạo mật khẩu."""
        if getattr(user, "google_id", None) or not user.password:
            raise ChangePasswordError(
                403, "GOOGLE_ACCOUNT",
                "Tài khoản đăng nhập bằng Google không dùng mật khẩu nên không thể đổi hoặc tạo mật khẩu.",
            )

    @classmethod
    def status(cls, db: Session, user: User) -> dict:
        now = utcnow()
        if getattr(user, "google_id", None) or not user.password:
            return {
                "pending": False, "code_active": False, "expires_in": 0, "resend_after": 0,
                "sends_left": 0, "email": mask_email(user.email), "locked": True, "locked_reason": "GOOGLE_ACCOUNT",
            }
        rows = cls._rows_in_window(db, user.id, now)
        latest = rows[-1] if rows else None
        active = cls._active_code(db, user.id)
        code_active = bool(active and active.expires_at > now)
        return {
            "pending": bool(latest and latest.created_at > now - PENDING_TTL),
            "code_active": code_active,
            "expires_in": _seconds(active.expires_at - now) if code_active else 0,
            "resend_after": cls._resend_wait(rows, now),
            "sends_left": max(0, MAX_SENDS_PER_WINDOW - len(rows)),
            "email": mask_email(user.email),
            "locked": False,
            "locked_reason": None,
        }

    # ── Bước 1: gửi mã ───────────────────────────────────────────────────────
    @classmethod
    def send_code(cls, db: Session, user: User, current_password: str, new_password: str, confirm_password: str) -> dict:
        cls._ensure_password_account(user)
        limiter_key = f"user:{user.id}"
        blocked = wrong_password_limiter.retry_after(limiter_key)
        if blocked is not None:
            raise ChangePasswordError(
                429, "TOO_MANY_WRONG_PASSWORDS",
                f"Bạn đã nhập sai mật khẩu hiện tại quá nhiều lần. Vui lòng thử lại sau {math.ceil(blocked / 60)} phút.",
                retry_after=math.ceil(blocked),
            )
        if not verify_password(current_password, user.password):
            wrong_password_limiter.check(limiter_key)
            raise ChangePasswordError(400, "WRONG_CURRENT_PASSWORD", "Mật khẩu hiện tại không đúng.")
        wrong_password_limiter.forget(limiter_key)

        config = system_settings_service.safe_config(db)
        problem = password_problem(
            current_password, new_password, confirm_password, system_settings_service.password_min_length(config)
        )
        if problem:
            raise ChangePasswordError(400, "INVALID_NEW_PASSWORD", problem)

        cls._ensure_can_send(db, user.id)
        return cls._issue_code(db, user, hash_password(new_password))

    # ── Gửi lại mã ───────────────────────────────────────────────────────────
    @classmethod
    def resend(cls, db: Session, user: User) -> dict:
        cls._ensure_password_account(user)
        now = utcnow()
        latest = (
            db.query(PasswordResetCode)
            .filter(
                PasswordResetCode.user_id == user.id,
                PasswordResetCode.purpose == PURPOSE_CHANGE,
                PasswordResetCode.created_at > now - PENDING_TTL,
            )
            .order_by(PasswordResetCode.created_at.desc(), PasswordResetCode.id.desc())
            .first()
        )
        if latest is None:
            raise ChangePasswordError(
                400, "CHANGE_PASSWORD_RESTART",
                "Yêu cầu đổi mật khẩu đã hết hạn. Vui lòng nhập lại mật khẩu để nhận mã mới.",
            )
        cls._ensure_can_send(db, user.id)
        return cls._issue_code(db, user, latest.new_password_hash)

    @classmethod
    def _ensure_can_send(cls, db: Session, user_id: int) -> None:
        now = utcnow()
        rows = cls._rows_in_window(db, user_id, now)
        wait = cls._resend_wait(rows, now)
        if wait <= 0:
            return
        if len(rows) >= MAX_SENDS_PER_WINDOW:
            raise ChangePasswordError(
                429, "SEND_LIMIT_REACHED",
                f"Bạn đã yêu cầu mã {MAX_SENDS_PER_WINDOW} lần trong 1 giờ. "
                f"Vui lòng thử lại sau {math.ceil(wait / 60)} phút.",
                retry_after=wait,
            )
        raise ChangePasswordError(
            429, "RESEND_TOO_SOON", f"Vui lòng đợi {wait} giây trước khi gửi lại mã.", retry_after=wait,
        )

    @classmethod
    def _issue_code(cls, db: Session, user: User, new_password_hash: str) -> dict:
        """Hủy mã cũ, tạo mã mới và gửi email. Gửi mail lỗi → không lưu gì (không tính vào số lần gửi)."""
        now = utcnow()
        code = generate_otp()
        try:
            (
                db.query(PasswordResetCode)
                .filter(
                    PasswordResetCode.user_id == user.id,
                    PasswordResetCode.purpose == PURPOSE_CHANGE,
                    PasswordResetCode.invalidated_at.is_(None),
                )
                .update({PasswordResetCode.invalidated_at: now}, synchronize_session=False)
            )
            # Dọn dòng cũ hơn 1 ngày của tài khoản này.
            (
                db.query(PasswordResetCode)
                .filter(PasswordResetCode.user_id == user.id, PasswordResetCode.created_at < now - timedelta(days=1))
                .delete(synchronize_session=False)
            )
            db.add(PasswordResetCode(
                user_id=user.id,
                purpose=PURPOSE_CHANGE,
                code_hash=hash_code(user.id, code),
                new_password_hash=new_password_hash,
                expires_at=now + CODE_TTL,
                attempts=0,
                created_at=now,
            ))
            db.flush()

            subject, html, text = otp_email(user.full_name, code, int(CODE_TTL.total_seconds() // 60))
            send_email(user.email, subject, html, text)
            db.commit()
        except MailSendError as error:
            db.rollback()
            raise ChangePasswordError(503, "MAIL_SEND_FAILED", str(error)) from None
        except Exception:
            db.rollback()
            raise
        logger.info("Password change code sent for user id=%s", user.id)
        return cls.status(db, user)

    # ── Bước 2: xác nhận mã ──────────────────────────────────────────────────
    @classmethod
    def verify(cls, db: Session, user: User, code: str) -> dict:
        cls._ensure_password_account(user)
        code = code.strip()
        if len(code) != OTP_LENGTH or not code.isascii() or not code.isdigit():
            raise ChangePasswordError(400, "INVALID_CODE_FORMAT", f"Mã xác nhận gồm {OTP_LENGTH} chữ số.")

        now = utcnow()
        row = cls._active_code(db, user.id, lock=True)
        if row is None:
            db.rollback()
            raise ChangePasswordError(
                400, "CODE_NOT_FOUND",
                "Không có mã xác nhận nào đang hiệu lực. Vui lòng bấm \"Gửi lại mã\" để nhận mã mới.",
            )
        if row.expires_at <= now:
            db.rollback()
            raise ChangePasswordError(400, "CODE_EXPIRED", "Mã xác nhận đã hết hạn. Vui lòng bấm \"Gửi lại mã\".")

        if not hmac.compare_digest(row.code_hash, hash_code(user.id, code)):
            row.attempts = (row.attempts or 0) + 1
            attempts_left = MAX_ATTEMPTS - row.attempts
            if attempts_left <= 0:
                row.invalidated_at = now
            db.commit()
            if attempts_left <= 0:
                raise ChangePasswordError(
                    400, "TOO_MANY_ATTEMPTS",
                    f"Bạn đã nhập sai mã {MAX_ATTEMPTS} lần nên mã đã bị hủy. Vui lòng yêu cầu mã mới.",
                )
            raise ChangePasswordError(
                400, "CODE_INVALID", f"Mã xác nhận không đúng. Bạn còn {attempts_left} lần thử.",
                attempts_left=attempts_left,
            )

        changed_at = now.replace(microsecond=0)
        user.password = row.new_password_hash
        user.password_changed_at = changed_at
        db.query(PasswordResetCode).filter(PasswordResetCode.user_id == user.id).delete(synchronize_session=False)
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        logger.info("Password changed for user id=%s", user.id)

        # Token mới cho phiên hiện tại; token cũ (cấp trước changed_at) đều bị từ chối.
        role_name = normalize_role_name(user.role.name if user.role else None)
        access_token = generate_token(
            data={"sub": str(user.id), "email": user.email, "role": role_name},
            exprices_delta=system_settings_service.session_minutes(system_settings_service.safe_config(db)),
        )

        subject, html, text = password_changed_email(user.full_name, changed_at)
        try:
            send_email(user.email, subject, html, text)
        except MailSendError:
            logger.warning("Password changed for user id=%s but the notification email failed.", user.id)
        return {"access_token": access_token}
