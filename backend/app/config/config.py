from functools import lru_cache
from typing import List, Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    KidSpeak Backend Settings.
    Toàn bộ cấu hình được nạp từ file .env thông qua alias của từng Field.
    """
    # Cấu hình ứng dụng
    app_name: str = Field(default="KidSpeak-Backend", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=True, alias="DEBUG")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")

    # Bảo mật & JWT
    secret_key: str = Field(..., alias="SECRET_KEY")
    algorithm: str = Field(default="HS256", alias="ALGORITHM")
    access_token_expire_minutes: int = Field(default=60, alias="ACCESS_TOKEN_EXPIRE_MINUTES")

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        """Reject missing-quality and known placeholder JWT signing keys."""
        placeholders = {
            "replace-with-a-very-strong-secret-key",
            "your-secret-key",
            "changeme",
        }
        if (
            value != value.strip()
            or len(value) < 32
            or len(set(value)) < 4
            or value.casefold() in placeholders
        ):
            raise ValueError(
                "SECRET_KEY must be at least 32 characters of non-placeholder "
                "random data; generate one with secrets.token_urlsafe(32)"
            )
        return value

    # Cơ sở dữ liệu (PostgreSQL Local)
    db_host: str = Field(default="localhost", alias="DB_HOST")
    db_port: int = Field(default=5432, alias="DB_PORT")
    db_user: str = Field(default="postgres", alias="DB_USER")
    db_password: str = Field(..., alias="DB_PASSWORD")
    db_name: str = Field(default="kidspeak_db", alias="DB_NAME")
    database_url_env: Optional[str] = Field(default=None, alias="DATABASE_URL")

    # CORS
    allowed_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173", alias="ALLOWED_ORIGINS")

    # AI Service
    ai_service_url: str = Field(default="http://localhost:8001", alias="AI_SERVICE_URL")
    # Chấm phát âm chạy wav2vec2 trên CPU: lượt đầu sau khi khởi động có thể chậm.
    ai_timeout_seconds: float = Field(default=60.0, alias="AI_TIMEOUT_SECONDS")
    # File ghi âm tối đa học sinh được gửi lên để chấm.
    practice_recording_max_bytes: int = Field(default=5 * 1024 * 1024, alias="PRACTICE_RECORDING_MAX_BYTES")
    # Hai lượt luyện cách nhau không quá số phút này thì tính chung một buổi luyện (practice_sessions).
    practice_session_gap_minutes: int = Field(default=30, ge=1, alias="PRACTICE_SESSION_GAP_MINUTES")

    # Text-to-Speech Service (thư mục text-to-speech, mặc định cổng 5000)
    tts_service_url: str = Field(default="http://127.0.0.1:5000", alias="TTS_SERVICE_URL")
    tts_timeout_seconds: float = Field(default=60.0, alias="TTS_TIMEOUT_SECONDS")
    tts_max_retries: int = Field(default=2, alias="TTS_MAX_RETRIES")
    tts_retry_backoff_seconds: float = Field(default=1.0, alias="TTS_RETRY_BACKOFF_SECONDS")
    tts_language: str = Field(default="vi", alias="TTS_LANGUAGE")
    tts_voice: str = Field(default="default", alias="TTS_VOICE")

    # Media Storage (MinIO)
    minio_endpoint: str = Field(default="localhost:9000", alias="MINIO_ENDPOINT")
    minio_root_user: str = Field(default="minioadmin", alias="MINIO_ROOT_USER")
    minio_root_password: str = Field(default="minioadmin", alias="MINIO_ROOT_PASSWORD")
    minio_bucket_name: str = Field(default="kidspeak-media", alias="MINIO_BUCKET_NAME")
    minio_secure: bool = Field(default=False, alias="MINIO_SECURE")
    minio_public_endpoint: Optional[str] = Field(default=None, alias="MINIO_PUBLIC_ENDPOINT")
    media_url_expiry_seconds: int = Field(default=1800, alias="MEDIA_URL_EXPIRY_SECONDS")
    media_image_max_bytes: int = Field(default=5 * 1024 * 1024, alias="MEDIA_IMAGE_MAX_BYTES")
    media_audio_max_bytes: int = Field(default=25 * 1024 * 1024, alias="MEDIA_AUDIO_MAX_BYTES")

    # Gửi email qua SMTP Gmail (STARTTLS cổng 587), đăng nhập bằng App Password của Google.
    gmail_user: str = Field(default="", alias="GMAIL_USER")
    gmail_app_password: str = Field(default="", alias="GMAIL_APP_PASSWORD")
    mail_from_name: str = Field(default="KidSpeak", alias="MAIL_FROM_NAME")
    smtp_host: str = Field(default="smtp.gmail.com", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_timeout_seconds: float = Field(default=20.0, alias="SMTP_TIMEOUT_SECONDS")

    # Đăng nhập bằng Google (Google Identity Services): chỉ cần Client ID, KHÔNG dùng Client Secret.
    # Trống → tắt đăng nhập Google (API trả GOOGLE_LOGIN_NOT_CONFIGURED).
    google_client_id: str = Field(default="", alias="GOOGLE_CLIENT_ID")

    # Lộ trình học tập (thang điểm 0–100)
    # Điểm trung bình lộ trình tối thiểu để tự động lên cấp.
    level_up_min_avg_score: float = Field(default=70.0, alias="LEVEL_UP_MIN_AVG_SCORE")
    # Một từ được tính là "xong" khi điểm cao nhất của học sinh đạt ngưỡng này.
    word_completed_min_score: float = Field(default=50.0, alias="WORD_COMPLETED_MIN_SCORE")
    # Mục tiêu tuần của học sinh: số từ khác nhau cần luyện trong một tuần (Thứ 2 → Chủ nhật).
    weekly_goal_words: int = Field(default=20, ge=1, alias="WEEKLY_GOAL_WORDS")

    # Cấu hình nạp .env (Tương thích Pydantic v2 & pydantic-settings)
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @property
    def database_url(self) -> str:
        """Tự động xây dựng connection string PostgreSQL chuẩn driver psycopg2"""
        url = self.database_url_env
        if not url:
            url = f"postgresql+psycopg2://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_name}"
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url

    @property
    def cors_origins(self) -> List[str]:
        """Tách chuỗi CORS từ .env thành danh sách origins"""
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    def __getattr__(self, name: str):
        """Cho phép gọi biến dạng chữ HOA hoặc chữ thường (ví dụ: settings.DB_HOST hoặc settings.db_host)"""
        lower = name.lower()
        if lower in self.__dict__:
            return self.__dict__[lower]
        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{name}'")


@lru_cache
def get_settings() -> Settings:
    """Dependency Provider có cache để nạp Settings singleton"""
    return Settings()


# Instance singleton để import trực tiếp ở các module khác
settings = get_settings()
