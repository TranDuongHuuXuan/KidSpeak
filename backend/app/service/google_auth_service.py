"""Đăng nhập bằng Google (Google Identity Services).

Luồng: frontend hiện nút "Sign in with Google" → Google trả ID token (JWT do Google ký)
→ POST /auth/google {credential} → backend xác minh chữ ký + Client ID + email đã xác minh
→ tìm / tạo tài khoản → cấp JWT của KidSpeak như đăng nhập thường.

Quy tắc (đã chốt):
- Đã có tài khoản Google (google_id trùng) → đăng nhập.
- Email trùng tài khoản đã có trong hệ thống (đăng ký bằng mật khẩu) → báo lỗi email đã tồn tại,
  KHÔNG tự liên kết.
- Email mới → tạo ngay tài khoản HỌC SINH (ngày sinh để trống, bổ sung sau ở Hồ sơ), password NULL,
  tải ảnh Google làm ảnh đại diện (lỗi tải ảnh không làm hỏng đăng ký).
- Tài khoản Google không có mật khẩu → không đổi / tạo mật khẩu.
- Tôn trọng cấu hình hệ thống: bảo trì toàn hệ thống, tạm dừng đăng ký, thời lượng phiên.
"""
from __future__ import annotations

import logging
from datetime import datetime
from urllib.parse import urlparse

import httpx
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.config.config import settings
from app.core.rate_limiter import RateLimiter
from app.core.roles import STUDENT_ROLE_ID, STUDENT_ROLE_NAME
from app.core.security import normalize_role_name
from app.models.role import Role
from app.models.user import User
from app.service.media_storage_service import MediaStorageError, MediaValidationError, media_storage_service
from app.service.system_settings_service import system_settings_service
from app.utils.auth import generate_token

logger = logging.getLogger("kidspeak.google_auth")

GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
AVATAR_HOST_SUFFIX = ".googleusercontent.com"
AVATAR_SIZE = 256
AVATAR_TIMEOUT_SECONDS = 5.0
AVATAR_EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}

# Chống dò / spam: tối đa 20 lượt / phút cho mỗi IP.
google_login_limiter = RateLimiter(limit=20, window_seconds=60)


class GoogleAuthError(Exception):
    def __init__(self, status_code: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = extra


def verify_google_id_token(credential: str, client_id: str) -> dict:
    """Xác minh ID token bằng thư viện chính thức của Google (chữ ký, hạn dùng, audience).

    Tách riêng để test có thể thay bằng hàm giả.
    """
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(credential, google_requests.Request(), client_id)


def download_google_avatar(url: str) -> tuple[bytes, str] | None:
    """Tải ảnh đại diện Google. Chỉ chấp nhận https://*.googleusercontent.com (chống SSRF)."""
    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host.endswith(AVATAR_HOST_SUFFIX):
        return None
    # Ảnh Google mặc định 96px; hậu tố =sNNN-c yêu cầu bản lớn hơn.
    if "=" in parsed.path.rsplit("/", 1)[-1]:
        url = url.rsplit("=", 1)[0]
    url = f"{url}=s{AVATAR_SIZE}-c"
    max_bytes = settings.media_image_max_bytes
    with httpx.Client(timeout=AVATAR_TIMEOUT_SECONDS, follow_redirects=False) as client:
        response = client.get(url)
    if response.status_code != 200 or len(response.content) > max_bytes or not response.content:
        return None
    content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    return response.content, content_type


class GoogleAuthService:
    def __init__(self, verifier=verify_google_id_token, avatar_downloader=download_google_avatar):
        self.verifier = verifier
        self.avatar_downloader = avatar_downloader

    # ── Xác minh token ──────────────────────────────────────────────────────
    def _claims(self, credential: str) -> dict:
        client_id = (settings.google_client_id or "").strip()
        if not client_id:
            raise GoogleAuthError(
                503, "GOOGLE_LOGIN_NOT_CONFIGURED", "Đăng nhập bằng Google chưa được cấu hình trên máy chủ."
            )
        try:
            claims = self.verifier(credential, client_id)
        except Exception:  # noqa: BLE001 — chữ ký sai, hết hạn, sai audience, lỗi tải khóa của Google
            raise GoogleAuthError(401, "GOOGLE_TOKEN_INVALID", "Phiên đăng nhập Google không hợp lệ hoặc đã hết hạn. Vui lòng thử lại.") from None

        if claims.get("iss") not in GOOGLE_ISSUERS or claims.get("aud") != client_id:
            raise GoogleAuthError(401, "GOOGLE_TOKEN_INVALID", "Phiên đăng nhập Google không hợp lệ. Vui lòng thử lại.")
        if not claims.get("sub") or not claims.get("email"):
            raise GoogleAuthError(401, "GOOGLE_TOKEN_INVALID", "Tài khoản Google không cung cấp email.")
        if claims.get("email_verified") not in (True, "true"):
            raise GoogleAuthError(403, "GOOGLE_EMAIL_NOT_VERIFIED", "Email Google của bạn chưa được xác minh.")
        return claims

    # ── Đăng nhập / đăng ký ──────────────────────────────────────────────────
    def login(self, db: Session, credential: str, client_key: str = "") -> dict:
        """Trả {"user": User, "created": bool, "access_token": str, "role_name": str}."""
        if google_login_limiter.check(f"google:{client_key}") is not None:
            raise GoogleAuthError(429, "TOO_MANY_REQUESTS", "Bạn thao tác quá nhanh. Vui lòng thử lại sau ít phút.")

        claims = self._claims(credential)
        google_id = str(claims["sub"])
        email = str(claims["email"]).strip().lower()
        config = system_settings_service.safe_config(db)

        user = (
            db.query(User).options(joinedload(User.role)).filter(User.google_id == google_id).first()
        )
        created = False
        if user is None:
            if db.query(User.id).filter(User.email.ilike(email)).first():
                raise GoogleAuthError(
                    409, "EMAIL_EXISTS",
                    "Email này đã tồn tại trong hệ thống. Vui lòng đăng nhập bằng email và mật khẩu.",
                )
            # Tài khoản mới luôn là học sinh → chặn trước khi tạo nếu đang bảo trì / tạm dừng đăng ký.
            for blocked in (
                system_settings_service.login_blocked(config, STUDENT_ROLE_NAME),
                system_settings_service.registration_blocked(config),
            ):
                if blocked:
                    raise GoogleAuthError(blocked.pop("status"), blocked.pop("code"), blocked.pop("message"), **blocked)
            user = self._create_student(db, google_id, email, claims)
            created = True

        if not user.is_active:
            raise GoogleAuthError(
                403, "ACCOUNT_DISABLED",
                "Tài khoản của quý khách đã bị khóa. Vui lòng liên hệ bộ phận hỗ trợ để được giải quyết.",
            )
        role_name = normalize_role_name(user.role.name if user.role else None)
        if role_name not in {"STUDENT", "EXPERT", "ADMIN"}:
            raise GoogleAuthError(403, "ROLE_INVALID", "Tài khoản chưa được cấp quyền hợp lệ.")
        blocked = system_settings_service.login_blocked(config, role_name)
        if blocked:
            raise GoogleAuthError(blocked.pop("status"), blocked.pop("code"), blocked.pop("message"), **blocked)

        if created:
            self._import_avatar(db, user, claims.get("picture"))

        access_token = generate_token(
            data={"sub": str(user.id), "email": user.email, "role": role_name},
            exprices_delta=system_settings_service.session_minutes(config),
        )
        return {"user": user, "created": created, "access_token": access_token, "role_name": role_name}

    @staticmethod
    def _display_name(claims: dict, email: str) -> str:
        name = " ".join(str(claims.get("name") or "").split())[:100]
        if len(name) >= 2:
            return name
        fallback = email.split("@", 1)[0][:100]
        return fallback if len(fallback) >= 2 else "Học sinh KidSpeak"

    def _create_student(self, db: Session, google_id: str, email: str, claims: dict) -> User:
        role = db.query(Role).filter(Role.id == STUDENT_ROLE_ID, Role.name == STUDENT_ROLE_NAME).first()
        if not role:
            raise RuntimeError("Canonical STUDENT role (id=2) is not configured. Run Alembic migrations.")
        now = datetime.utcnow()
        user = User(
            full_name=self._display_name(claims, email),
            email=email,
            password=None,
            google_id=google_id,
            role_id=role.id,
            date_of_birth=None,
            avatar=None,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            # Hai lượt đăng nhập cùng lúc / email vừa được đăng ký.
            db.rollback()
            raise GoogleAuthError(
                409, "EMAIL_EXISTS",
                "Email này đã tồn tại trong hệ thống. Vui lòng đăng nhập bằng email và mật khẩu.",
            ) from None
        db.refresh(user)
        logger.info("Created student account id=%s via Google", user.id)
        return user

    def _import_avatar(self, db: Session, user: User, picture: str | None) -> None:
        """Lưu ảnh Google vào MinIO (giống ảnh tự tải lên). Mọi lỗi đều bỏ qua."""
        if not picture:
            return
        try:
            downloaded = self.avatar_downloader(picture)
            if not downloaded:
                return
            data, content_type = downloaded
            extension = AVATAR_EXTENSIONS.get(content_type)
            if not extension:
                return
            stored_type = media_storage_service.validate_media(data, extension, content_type, "image")
            object_key = f"users/avatars/{user.id}/google{extension}"
            media_storage_service.put_bytes(
                object_key, data, stored_type, {"media-type": "image", "source": "google"},
            )
            user.avatar = object_key
            db.commit()
        except (httpx.HTTPError, MediaStorageError, MediaValidationError, OSError) as error:
            db.rollback()
            logger.warning("Could not import Google avatar for user id=%s: %s", user.id, error.__class__.__name__)
        except Exception:  # noqa: BLE001
            db.rollback()
            logger.exception("Unexpected error while importing Google avatar for user id=%s", user.id)


google_auth_service = GoogleAuthService()
