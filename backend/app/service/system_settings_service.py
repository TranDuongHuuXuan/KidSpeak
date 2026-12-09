"""Cấu hình hệ thống.

Giai đoạn 1: bảo trì toàn hệ thống + trạng thái từng chức năng.
Giai đoạn 2: cấu hình tài khoản (cho phép đăng ký, cho phép gửi yêu cầu làm giáo viên),
bảo mật (độ dài mật khẩu tối thiểu, thời lượng phiên đăng nhập) và Tin nhắn dùng chung (role "ALL").
Giai đoạn 3: banner thông báo hệ thống (nội dung, màu, đối tượng, thời gian hiển thị, cho phép ẩn).
Học thử: chức năng "guest.learning" (role GUEST — khách chưa đăng nhập, kiểm tra ở controller /guest vì
middleware không xác thực khách) + cấu hình guest_learning (chủ đề mở, số từ mỗi chủ đề, lượt chấm / ngày).

Mỗi chức năng của học sinh / giáo viên có 3 trạng thái:
    active       — hoạt động bình thường
    maintenance  — vẫn hiện trên menu (nhãn "Bảo trì"), vào thì thấy màn hình bảo trì, API trả 503
    off          — ẩn khỏi menu, chặn truy cập, API trả 403

Thực thi ở 3 lớp: menu + router (frontend) và middleware (backend). Admin luôn được bỏ qua.
Backend chỉ chặn các API *dành riêng* cho chức năng; các API đọc dùng chung với trang
Tổng quan (luôn bật) chỉ được chặn ở giao diện để Tổng quan không bị hỏng.
"""
from __future__ import annotations

import copy
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config.config import settings
from app.core.logger import logger
from app.models.system_setting import SystemSetting

CONFIG_KEY = "system_config"

STATE_ACTIVE = "active"
STATE_MAINTENANCE = "maintenance"
STATE_OFF = "off"
STATES = (STATE_ACTIVE, STATE_MAINTENANCE, STATE_OFF)

CODE_SYSTEM_MAINTENANCE = "SYSTEM_MAINTENANCE"
CODE_FEATURE_MAINTENANCE = "FEATURE_MAINTENANCE"
CODE_FEATURE_DISABLED = "FEATURE_DISABLED"
CODE_REGISTRATION_DISABLED = "REGISTRATION_DISABLED"
CODE_TEACHER_REQUESTS_DISABLED = "TEACHER_REQUESTS_DISABLED"

ROLE_ALL = "ALL"  # chức năng dùng chung cho học sinh và giáo viên (vd. Tin nhắn)
ROLE_GUEST = "GUEST"  # khách chưa đăng nhập (Học thử)

BANNER_TONES = ("info", "warning", "success")
BANNER_AUDIENCES = ("ALL", "STUDENT", "EXPERT")  # ALL = mọi người, kể cả khách chưa đăng nhập
BANNER_MESSAGE_MAX = 300

PASSWORD_MIN_LENGTH_RANGE = (8, 32)
SESSION_MINUTES_RANGE = (15, 30 * 24 * 60)  # 15 phút – 30 ngày

GUEST_WORDS_PER_TOPIC_RANGE = (1, 20)
GUEST_DAILY_SCORES_RANGE = (1, 200)
GUEST_MAX_TOPICS = 12
GUEST_DEFAULT_TOPICS = 3  # chưa chọn chủ đề nào → mở các chủ đề đầu tiên

DEFAULT_SYSTEM_MESSAGE = "Hệ thống đang bảo trì để nâng cấp. Vui lòng quay lại sau."

# Khi bảo trì toàn hệ thống, tài khoản không phải Admin vẫn gọi được các API này
# (đăng nhập bị chặn riêng ở controller; /auth/me, đăng xuất... để giao diện hiển thị đúng).
MAINTENANCE_EXEMPT_PREFIXES = ("/auth/", "/system/")

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


@dataclass(frozen=True)
class ApiRule:
    pattern: str
    methods: frozenset[str] | None = None  # None = mọi method

    def matches(self, path: str, method: str) -> bool:
        if self.methods is not None and method not in self.methods:
            return False
        return re.match(self.pattern, path) is not None


@dataclass(frozen=True)
class Feature:
    key: str
    role: str
    label: str
    description: str
    api_rules: tuple[ApiRule, ...] = ()


FEATURES: tuple[Feature, ...] = (
    # ── Dùng chung ──────────────────────────────────────────────────────────
    Feature(
        "chat", ROLE_ALL, "Tin nhắn",
        "Trò chuyện giữa học sinh, giáo viên và Admin (cả API lẫn kết nối realtime).",
        (ApiRule(r"^/chat(/|$)"),),
    ),
    # ── Khách ───────────────────────────────────────────────────────────────
    Feature(
        "guest.learning", ROLE_GUEST, "Học thử",
        "Khách chưa đăng nhập học thử các chủ đề mở và được AI chấm phát âm (có giới hạn lượt).",
        (ApiRule(r"^/guest(/|$)"),),
    ),
    # ── Học sinh ────────────────────────────────────────────────────────────
    Feature(
        "student.topics", "STUDENT", "Chủ đề học tập",
        "Danh sách chủ đề, chi tiết chủ đề và lộ trình học.",
        # API bài học / lộ trình dùng chung với Tổng quan và Luyện phát âm → chỉ chặn ở giao diện.
    ),
    Feature(
        "student.pronunciation", "STUDENT", "Luyện phát âm",
        "Luyện phát âm từng từ và chấm điểm bằng AI.",
        (ApiRule(r"^/student/pronunciation(/|$)"),),
    ),
    Feature(
        "student.teachers", "STUDENT", "Đăng ký giáo viên",
        "Tìm giáo viên, xem bài học của giáo viên và đăng ký học.",
        (ApiRule(r"^/student/experts(/|$)"),),
    ),
    Feature(
        "student.results", "STUDENT", "Kết quả học tập",
        "Thống kê điểm, biểu đồ tiến bộ và lịch sử luyện tập.",
    ),
    Feature(
        "student.achievements", "STUDENT", "Thành tích",
        "Huy hiệu, chuỗi ngày học và mục tiêu tuần.",
    ),
    # ── Giáo viên ───────────────────────────────────────────────────────────
    Feature(
        "expert.content", "EXPERT", "Quản lý nội dung",
        "Chủ đề, bài học và từ vựng (thêm / sửa / xóa).",
        # Chỉ chặn thao tác ghi: Kho học liệu vẫn cần đọc danh sách bài học / từ vựng.
        (ApiRule(r"^/(lesson-categories|lessons)(/|$)", WRITE_METHODS),),
    ),
    Feature(
        "expert.learning_paths", "EXPERT", "Lộ trình học",
        "Tạo, sắp xếp và gán lộ trình học cho học viên.",
        (
            ApiRule(r"^/expert/learning-paths(/|$)"),
            ApiRule(r"^/expert/students/\d+/learning-paths(/|$)", WRITE_METHODS),
        ),
    ),
    Feature(
        "expert.students", "EXPERT", "Theo dõi học viên & tiến độ",
        "Danh sách học viên, hồ sơ và tiến độ học tập của từng học viên.",
        # Danh sách học viên dùng chung với Tổng quan / Hồ sơ → chỉ chặn trang chi tiết.
        (ApiRule(r"^/expert/students/\d+$", frozenset({"GET"})),),
    ),
    Feature(
        "expert.resources", "EXPERT", "Kho học liệu",
        "Tải lên học liệu và gắn vào từ vựng.",
        (ApiRule(r"^/expert/learning-resources(/|$)"),),
    ),
)

FEATURES_BY_KEY = {feature.key: feature for feature in FEATURES}

CACHE_TTL_SECONDS = 10.0


class SystemSettingsError(ValueError):
    """Dữ liệu cấu hình không hợp lệ (trả 400 cho Admin)."""


def _default_session_minutes() -> int:
    low, high = SESSION_MINUTES_RANGE
    return min(max(int(settings.ACCESS_TOKEN_EXPIRE_MINUTES or 60), low), high)


def _clamp_int(value, low: int, high: int, fallback: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return min(max(number, low), high)


def default_config() -> dict:
    return {
        "maintenance": {"enabled": False, "message": "", "until": None},
        "account": {"allow_registration": True, "allow_teacher_requests": True},
        "security": {
            "password_min_length": PASSWORD_MIN_LENGTH_RANGE[0],
            "session_minutes": _default_session_minutes(),
        },
        "banner": {
            "enabled": False,
            "message": "",
            "tone": "info",
            "audience": "ALL",
            "starts_at": None,
            "ends_at": None,
            "dismissible": True,
            "revision": 0,  # tăng mỗi lần đổi banner → banner mới hiện lại cả với người đã bấm ẩn
        },
        "guest_learning": {"lesson_ids": [], "words_per_topic": 5, "daily_scores": 15},
        "features": {feature.key: {"state": STATE_ACTIVE, "message": ""} for feature in FEATURES},
    }


def _lesson_id_list(value) -> list[int]:
    """Danh sách id bài học không trùng, giữ thứ tự Admin chọn."""
    result: list[int] = []
    for item in value if isinstance(value, list) else []:
        if isinstance(item, bool) or not isinstance(item, int) or item <= 0 or item in result:
            continue
        result.append(item)
    return result[:GUEST_MAX_TOPICS]


def _normalize(raw: dict | None) -> dict:
    """Gộp dữ liệu đã lưu với mặc định — bỏ khóa lạ, bổ sung chức năng mới thêm vào danh mục."""
    config = default_config()
    raw = raw if isinstance(raw, dict) else {}

    maintenance = raw.get("maintenance")
    if isinstance(maintenance, dict):
        config["maintenance"]["enabled"] = bool(maintenance.get("enabled"))
        config["maintenance"]["message"] = str(maintenance.get("message") or "")
        config["maintenance"]["until"] = maintenance.get("until") or None

    account = raw.get("account")
    if isinstance(account, dict):
        for key in ("allow_registration", "allow_teacher_requests"):
            if key in account:
                config["account"][key] = bool(account[key])

    security = raw.get("security")
    if isinstance(security, dict):
        defaults = config["security"]
        config["security"] = {
            "password_min_length": _clamp_int(
                security.get("password_min_length"), *PASSWORD_MIN_LENGTH_RANGE, defaults["password_min_length"]
            ),
            "session_minutes": _clamp_int(
                security.get("session_minutes"), *SESSION_MINUTES_RANGE, defaults["session_minutes"]
            ),
        }

    banner = raw.get("banner")
    if isinstance(banner, dict):
        current = config["banner"]
        current["enabled"] = bool(banner.get("enabled"))
        current["message"] = str(banner.get("message") or "")[:BANNER_MESSAGE_MAX]
        current["tone"] = banner.get("tone") if banner.get("tone") in BANNER_TONES else "info"
        current["audience"] = banner.get("audience") if banner.get("audience") in BANNER_AUDIENCES else "ALL"
        current["starts_at"] = banner.get("starts_at") or None
        current["ends_at"] = banner.get("ends_at") or None
        current["dismissible"] = banner.get("dismissible", True) is not False
        current["revision"] = _clamp_int(banner.get("revision"), 0, 2**31 - 1, 0)

    guest = raw.get("guest_learning")
    if isinstance(guest, dict):
        defaults = config["guest_learning"]
        config["guest_learning"] = {
            "lesson_ids": _lesson_id_list(guest.get("lesson_ids")),
            "words_per_topic": _clamp_int(
                guest.get("words_per_topic"), *GUEST_WORDS_PER_TOPIC_RANGE, defaults["words_per_topic"]
            ),
            "daily_scores": _clamp_int(guest.get("daily_scores"), *GUEST_DAILY_SCORES_RANGE, defaults["daily_scores"]),
        }

    features = raw.get("features")
    if isinstance(features, dict):
        for key, value in features.items():
            if key not in FEATURES_BY_KEY or not isinstance(value, dict):
                continue
            state = value.get("state")
            config["features"][key] = {
                "state": state if state in STATES else STATE_ACTIVE,
                "message": str(value.get("message") or ""),
            }
    return config


def _to_utc_iso(value) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as error:
            raise SystemSettingsError("Thời gian dự kiến hoàn tất không hợp lệ.") from error
    if not isinstance(value, datetime):
        raise SystemSettingsError("Thời gian dự kiến hoàn tất không hợp lệ.")
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SystemSettingsService:
    def __init__(self) -> None:
        self._cache: dict | None = None
        self._cache_at = 0.0

    # ── Đọc / ghi ───────────────────────────────────────────────────────────
    def invalidate(self) -> None:
        self._cache = None
        self._cache_at = 0.0

    def get_config(self, db: Session) -> dict:
        row = db.get(SystemSetting, CONFIG_KEY)
        return _normalize(row.value if row else None)

    def safe_config(self, db: Session) -> dict:
        """Như get_config nhưng lỗi DB (vd. chưa chạy migration) → mặc định, không làm hỏng luồng gọi."""
        try:
            return self.get_config(db)
        except Exception as error:  # noqa: BLE001
            try:
                db.rollback()
            except Exception:  # noqa: BLE001
                pass
            logger.warning(f"Không đọc được cấu hình hệ thống, dùng mặc định: {error.__class__.__name__}")
            return default_config()

    def get_cached_config(self, session_factory) -> dict:
        """Cấu hình cho middleware: cache ngắn để không truy vấn DB ở mọi request.

        Lỗi DB (vd. chưa chạy migration) → dùng mặc định (mọi thứ hoạt động) thay vì làm sập API.
        """
        now = time.monotonic()
        if self._cache is not None and now - self._cache_at < CACHE_TTL_SECONDS:
            return self._cache
        db = session_factory()
        try:
            config = self.safe_config(db)
        finally:
            db.close()
        self._cache, self._cache_at = config, now
        return config

    def admin_view(self, db: Session) -> dict:
        row = db.get(SystemSetting, CONFIG_KEY)
        config = _normalize(row.value if row else None)
        updater = row.updater if row else None
        return {
            **config,
            "catalog": [
                {
                    "key": feature.key,
                    "role": feature.role,
                    "label": feature.label,
                    "description": feature.description,
                    "backend_enforced": bool(feature.api_rules),
                }
                for feature in FEATURES
            ],
            "updated_at": (row.updated_at.strftime("%Y-%m-%dT%H:%M:%SZ") if row and row.updated_at else None),
            "updated_by": (
                {"id": updater.id, "full_name": updater.full_name, "email": updater.email} if updater else None
            ),
        }

    def update(self, db: Session, payload: dict, admin) -> dict:
        """Ghi đè từng phần: chỉ các khóa có trong payload được thay đổi."""
        row = db.get(SystemSetting, CONFIG_KEY)
        config = _normalize(row.value if row else None)

        maintenance = payload.get("maintenance")
        if maintenance is not None:
            merged = {**config["maintenance"], **maintenance}
            merged["enabled"] = bool(merged.get("enabled"))
            merged["message"] = (merged.get("message") or "").strip()
            merged["until"] = _to_utc_iso(merged.get("until"))
            config["maintenance"] = merged

        account = payload.get("account")
        if account is not None:
            for key in ("allow_registration", "allow_teacher_requests"):
                if account.get(key) is not None:
                    config["account"][key] = bool(account[key])

        security = payload.get("security")
        if security is not None:
            ranges = {
                "password_min_length": (PASSWORD_MIN_LENGTH_RANGE, "Độ dài mật khẩu tối thiểu phải từ {} đến {} ký tự."),
                "session_minutes": (SESSION_MINUTES_RANGE, "Thời lượng phiên đăng nhập phải từ {} đến {} phút."),
            }
            for key, ((low, high), message) in ranges.items():
                value = security.get(key)
                if value is None:
                    continue
                if not isinstance(value, int) or not low <= value <= high:
                    raise SystemSettingsError(message.format(low, high))
                config["security"][key] = value

        banner = payload.get("banner")
        if banner is not None:
            config["banner"] = self._merge_banner(config["banner"], banner)

        guest = payload.get("guest_learning")
        if guest is not None:
            config["guest_learning"] = self._merge_guest_learning(db, config["guest_learning"], guest)

        features = payload.get("features")
        if features is not None:
            unknown = [key for key in features if key not in FEATURES_BY_KEY]
            if unknown:
                raise SystemSettingsError(f"Chức năng không tồn tại: {', '.join(sorted(unknown))}.")
            for key, value in features.items():
                state = value.get("state", config["features"][key]["state"])
                if state not in STATES:
                    raise SystemSettingsError("Trạng thái chức năng phải là Hoạt động, Bảo trì hoặc Tắt.")
                message = value.get("message", config["features"][key]["message"])
                config["features"][key] = {"state": state, "message": (message or "").strip()}

        if row is None:
            row = SystemSetting(key=CONFIG_KEY)
            db.add(row)
        row.value = copy.deepcopy(config)  # gán object mới để SQLAlchemy nhận thay đổi JSON
        row.updated_by = getattr(admin, "id", None)
        row.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(row)
        self.invalidate()
        return self.admin_view(db)

    @staticmethod
    def _merge_guest_learning(db: Session, current: dict, changes: dict) -> dict:
        merged = dict(current)
        ranges = {
            "words_per_topic": (GUEST_WORDS_PER_TOPIC_RANGE, "Số từ học thử mỗi chủ đề phải từ {} đến {}."),
            "daily_scores": (GUEST_DAILY_SCORES_RANGE, "Số lượt chấm thử mỗi ngày phải từ {} đến {}."),
        }
        for key, ((low, high), message) in ranges.items():
            value = changes.get(key)
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise SystemSettingsError(message.format(low, high))
            merged[key] = value

        lesson_ids = changes.get("lesson_ids")
        if lesson_ids is not None:
            if len(set(lesson_ids)) > GUEST_MAX_TOPICS:
                raise SystemSettingsError(f"Chỉ chọn tối đa {GUEST_MAX_TOPICS} chủ đề học thử.")
            ids = _lesson_id_list(lesson_ids)
            if ids:
                from app.models.lesson import Lesson  # tránh import vòng

                open_ids = {
                    row.id for row in db.query(Lesson.id).filter(
                        Lesson.id.in_(ids), Lesson.approval_status == "approved", Lesson.is_active.is_(True),
                    )
                }
                missing = [lesson_id for lesson_id in ids if lesson_id not in open_ids]
                if missing:
                    raise SystemSettingsError(
                        "Chỉ chọn được bài học đã duyệt và đang mở. Không hợp lệ: "
                        + ", ".join(str(item) for item in missing) + "."
                    )
            merged["lesson_ids"] = ids
        return merged

    @staticmethod
    def _merge_banner(current: dict, changes: dict) -> dict:
        merged = {**current}
        for key in ("enabled", "message", "tone", "audience", "starts_at", "ends_at", "dismissible"):
            if key in changes:
                merged[key] = changes[key]
        merged["enabled"] = bool(merged["enabled"])
        merged["dismissible"] = merged["dismissible"] is not False
        merged["message"] = (merged["message"] or "").strip()
        if len(merged["message"]) > BANNER_MESSAGE_MAX:
            raise SystemSettingsError(f"Nội dung banner tối đa {BANNER_MESSAGE_MAX} ký tự.")
        if merged["enabled"] and not merged["message"]:
            raise SystemSettingsError("Vui lòng nhập nội dung banner trước khi bật.")
        if merged["tone"] not in BANNER_TONES:
            raise SystemSettingsError("Màu banner không hợp lệ.")
        if merged["audience"] not in BANNER_AUDIENCES:
            raise SystemSettingsError("Đối tượng xem banner không hợp lệ.")
        merged["starts_at"] = _to_utc_iso(merged["starts_at"])
        merged["ends_at"] = _to_utc_iso(merged["ends_at"])
        if merged["starts_at"] and merged["ends_at"] and merged["ends_at"] <= merged["starts_at"]:
            raise SystemSettingsError("Thời gian kết thúc banner phải sau thời gian bắt đầu.")
        content_keys = ("enabled", "message", "tone", "audience", "starts_at", "ends_at", "dismissible")
        if any(merged[key] != current.get(key) for key in content_keys):
            merged["revision"] = int(current.get("revision") or 0) + 1
        return merged

    @staticmethod
    def active_banner(config: dict, now: datetime | None = None) -> dict | None:
        """Banner đang trong thời gian hiển thị (lọc theo đối tượng làm ở frontend)."""
        banner = config["banner"]
        if not banner["enabled"] or not banner["message"]:
            return None
        now_iso = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if banner["starts_at"] and now_iso < banner["starts_at"]:
            return None
        if banner["ends_at"] and now_iso >= banner["ends_at"]:
            return None
        return {
            "id": banner["revision"],
            "message": banner["message"],
            "tone": banner["tone"],
            "audience": banner["audience"],
            "dismissible": banner["dismissible"],
            "ends_at": banner["ends_at"],
        }

    # ── Trạng thái công khai (frontend đọc khi khởi động + định kỳ) ────────
    @classmethod
    def public_status(cls, config: dict, now: datetime | None = None) -> dict:
        maintenance = config["maintenance"]
        return {
            "banner": cls.active_banner(config, now),
            "account": dict(config["account"]),
            "security": {"password_min_length": config["security"]["password_min_length"]},
            "maintenance": {
                "enabled": maintenance["enabled"],
                "message": maintenance["message"] or DEFAULT_SYSTEM_MESSAGE,
                "until": maintenance["until"],
            },
            "features": {
                key: {
                    "role": FEATURES_BY_KEY[key].role,
                    "label": FEATURES_BY_KEY[key].label,
                    "state": value["state"],
                    "message": value["message"],
                }
                for key, value in config["features"].items()
            },
        }

    # ── Kiểm tra quyền truy cập API (middleware) ───────────────────────────
    @staticmethod
    def check_access(config: dict, role: str | None, path: str, method: str) -> dict | None:
        """Trả None nếu được phép, ngược lại {status, code, message[, feature, until]}.

        path: đường dẫn đã bỏ tiền tố /api.
        """
        if role == "ADMIN":
            return None

        maintenance = config["maintenance"]
        if maintenance["enabled"] and not path.startswith(MAINTENANCE_EXEMPT_PREFIXES):
            return {
                "status": 503,
                "code": CODE_SYSTEM_MAINTENANCE,
                "message": maintenance["message"] or DEFAULT_SYSTEM_MESSAGE,
                "until": maintenance["until"],
            }

        for feature in FEATURES:
            if feature.role not in (role, ROLE_ALL) or not feature.api_rules:
                continue
            state = config["features"].get(feature.key, {}).get("state", STATE_ACTIVE)
            if state == STATE_ACTIVE:
                continue
            if not any(rule.matches(path, method) for rule in feature.api_rules):
                continue
            custom = config["features"][feature.key].get("message") or ""
            if state == STATE_MAINTENANCE:
                return {
                    "status": 503,
                    "code": CODE_FEATURE_MAINTENANCE,
                    "feature": feature.key,
                    "message": custom or f"Chức năng «{feature.label}» đang bảo trì. Vui lòng quay lại sau.",
                }
            return {
                "status": 403,
                "code": CODE_FEATURE_DISABLED,
                "feature": feature.key,
                "message": custom or f"Chức năng «{feature.label}» hiện không khả dụng.",
            }
        return None

    @staticmethod
    def registration_blocked(config: dict) -> dict | None:
        if config["account"]["allow_registration"]:
            return None
        return {
            "status": 403,
            "code": CODE_REGISTRATION_DISABLED,
            "message": "Hệ thống đang tạm dừng đăng ký tài khoản mới. Vui lòng quay lại sau.",
        }

    @staticmethod
    def teacher_requests_blocked(config: dict) -> dict | None:
        if config["account"]["allow_teacher_requests"]:
            return None
        return {
            "status": 403,
            "code": CODE_TEACHER_REQUESTS_DISABLED,
            "message": "Hệ thống đang tạm dừng nhận yêu cầu đăng ký làm giáo viên.",
        }

    @staticmethod
    def password_min_length(config: dict) -> int:
        return config["security"]["password_min_length"]

    @staticmethod
    def session_minutes(config: dict) -> int:
        return config["security"]["session_minutes"]

    def login_blocked(self, config: dict, role: str | None) -> dict | None:
        """Bảo trì toàn hệ thống: chỉ Admin được đăng nhập."""
        if role == "ADMIN" or not config["maintenance"]["enabled"]:
            return None
        return {
            "status": 503,
            "code": CODE_SYSTEM_MAINTENANCE,
            "message": config["maintenance"]["message"] or DEFAULT_SYSTEM_MESSAGE,
            "until": config["maintenance"]["until"],
        }


system_settings_service = SystemSettingsService()
