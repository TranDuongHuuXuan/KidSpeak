import socket
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from app.config.config import settings
from app.controller.auth_controller import auth_router
from app.controller.change_password_controller import change_password_router
from app.controller.forgot_password_controller import forgot_password_router
from app.controller.guest_learning_controller import (
    admin_guest_learning_router,
    guest_learning_router,
    guest_progress_router,
)
from app.controller.lesson_controller import lesson_router
from app.controller.media_controller import media_router
from app.controller.expert_upgrade_controller import upgrade_router
from app.controller.notification_controller import notification_router
from app.controller.admin_user_controller import admin_user_router
from app.controller.admin_lesson_controller import admin_lesson_router
from app.controller.admin_summary_controller import admin_summary_router
from app.controller.admin_announcement_controller import admin_announcement_router
from app.controller.chat_controller import chat_router
from app.controller.chat_ws_controller import chat_ws_router
from app.controller.student_lesson_controller import student_lesson_router
from app.controller.vocabulary_controller import vocabulary_router
from app.controller.expert_student_controller import expert_student_router
from app.controller.learning_resource_controller import learning_resource_router
from app.controller.admin_resource_review_controller import admin_resource_review_router
from app.controller.expert_learning_path_controller import expert_learning_path_router
from app.controller.student_learning_path_controller import student_learning_path_router
from app.controller.expert_dashboard_controller import expert_dashboard_router
from app.controller.expert_review_controller import admin_expert_review_router, expert_review_router
from app.controller.student_expert_controller import student_expert_router
from app.controller.student_achievement_controller import student_achievement_router
from app.controller.student_pronunciation_controller import student_pronunciation_router
from app.controller.system_settings_controller import admin_settings_router, system_router
from app.core.logger import logger
from app.middleware.auth_middleware import AuthMiddleware

API_PREFIX = "/api"

def check_connection(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup & Shutdown event handler"""
    # 1. Hiển thị banner KidSpeak
    logger.show_banner(app_name=settings.APP_NAME, version="1.0.0", env=settings.APP_ENV)

    # 2. Kiểm tra kết nối cơ sở dữ liệu (PostgreSQL Local)
    logger.info(f"🔌 Connecting to database at {settings.DB_HOST}:{settings.DB_PORT}...")
    if check_connection(settings.DB_HOST, settings.DB_PORT):
        logger.db_connected(f"PostgreSQL at {settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}")
    else:
        logger.db_error(f"Cannot reach PostgreSQL at {settings.DB_HOST}:{settings.DB_PORT} (Hãy đảm bảo PostgreSQL Local đang chạy trên cổng {settings.DB_PORT})")

    # 3. Kiểm tra kết nối MinIO Storage
    try:
        parts = settings.MINIO_ENDPOINT.split(":")
        m_host = parts[0]
        m_port = int(parts[1]) if len(parts) > 1 else 9000
        if check_connection(m_host, m_port):
            logger.minio_connected(f"MinIO at {settings.MINIO_ENDPOINT} (Bucket: {settings.MINIO_BUCKET_NAME})")
        else:
            logger.minio_error(f"Cannot reach MinIO at {settings.MINIO_ENDPOINT} (chưa bật MinIO container)")
    except Exception as e:
        logger.minio_error(str(e))

    # 4. Hiển thị thông tin tài liệu API
    doc_host = "127.0.0.1" if settings.HOST == "0.0.0.0" else settings.HOST

    logger.info("-" * 70)
    logger.info("📚 API Documentation:")
    logger.info(f"   Swagger UI: http://{doc_host}:{settings.PORT}/docs")
    logger.info(f"   ReDoc:      http://{doc_host}:{settings.PORT}/redoc")
    logger.info("-" * 70 + "\n")

    yield

    # Shutdown handler
    logger.info("👋 KidSpeak Backend is shutting down...")

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Backend API for KidSpeak - AI-powered Vietnamese pronunciation learning platform for children",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    field_messages = {
        "full_name": (
            "Họ và tên phải có từ 2 đến 100 ký tự."
        ),
        "email": "Email không đúng định dạng.",
        "password": (
            "Mật khẩu cần từ 8 ký tự, có chữ hoa, chữ thường, chữ số và ký tự đặc biệt."
        ),
        "date_of_birth": "Ngày sinh phải theo định dạng YYYY-MM-DD.",
        "otp": "Mã OTP phải có từ 4 đến 10 ký tự.",
        "code": "Mã xác nhận gồm 6 chữ số.",
        "current_password": "Mật khẩu hiện tại không hợp lệ.",
        "new_password": "Mật khẩu mới không hợp lệ.",
        "confirm_password": "Mật khẩu nhập lại không hợp lệ.",
    }
    field_labels = {
        "full_name": "họ và tên",
        "email": "email",
        "password": "mật khẩu",
        "date_of_birth": "ngày sinh",
        "code": "mã xác nhận",
        "current_password": "mật khẩu hiện tại",
        "new_password": "mật khẩu mới",
        "confirm_password": "mật khẩu nhập lại",
    }
    messages = []
    for error in exc.errors():
        location = error.get("loc", ())
        if error["type"] == "json_invalid" or location == ("body",):
            message = "Dữ liệu JSON không hợp lệ hoặc sai cấu trúc."
        else:
            field = location[-1] if location else None
            if error["type"] == "missing":
                label = field_labels.get(field, field)
                message = f"Vui lòng cung cấp {label}."
            else:
                message = field_messages.get(field, "Thông tin yêu cầu không hợp lệ.")
        if message not in messages:
            messages.append(message)

    is_admin_user_api = request.url.path.startswith(f"{API_PREFIX}/admin/users")
    content = {"success": False, "message": " ".join(messages)}
    if is_admin_user_api:
        content["code"] = "VALIDATION_ERROR"
    return JSONResponse(
        status_code=422 if is_admin_user_api else 400,
        content=content,
    )


app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(change_password_router, prefix=API_PREFIX)
app.include_router(forgot_password_router, prefix=API_PREFIX)
app.include_router(guest_learning_router, prefix=API_PREFIX)
app.include_router(guest_progress_router, prefix=API_PREFIX)
app.include_router(admin_guest_learning_router, prefix=API_PREFIX)
app.include_router(media_router, prefix=API_PREFIX)
app.include_router(lesson_router, prefix=API_PREFIX)
app.include_router(upgrade_router, prefix=API_PREFIX)
app.include_router(notification_router, prefix=API_PREFIX)
app.include_router(admin_user_router, prefix=API_PREFIX)
app.include_router(admin_lesson_router, prefix=API_PREFIX)
app.include_router(admin_summary_router, prefix=API_PREFIX)
app.include_router(admin_announcement_router, prefix=API_PREFIX)
app.include_router(chat_router, prefix=API_PREFIX)
app.include_router(chat_ws_router, prefix=API_PREFIX)
app.include_router(student_lesson_router, prefix=API_PREFIX)
app.include_router(vocabulary_router, prefix=API_PREFIX)
app.include_router(expert_student_router, prefix=API_PREFIX)
app.include_router(learning_resource_router, prefix=API_PREFIX)
app.include_router(admin_resource_review_router, prefix=API_PREFIX)
app.include_router(expert_learning_path_router, prefix=API_PREFIX)
app.include_router(student_learning_path_router, prefix=API_PREFIX)
app.include_router(student_expert_router, prefix=API_PREFIX)
app.include_router(expert_review_router, prefix=API_PREFIX)
app.include_router(expert_dashboard_router, prefix=API_PREFIX)
app.include_router(admin_expert_review_router, prefix=API_PREFIX)
app.include_router(student_achievement_router, prefix=API_PREFIX)
app.include_router(student_pronunciation_router, prefix=API_PREFIX)
app.include_router(system_router, prefix=API_PREFIX)
app.include_router(admin_settings_router, prefix=API_PREFIX)
app.add_middleware(AuthMiddleware, api_prefix=API_PREFIX)

# Cấu hình CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {
        "status": "online",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "docs_url": "/docs",
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "services": {
            "api": "up",
            "ai_service_url": settings.AI_SERVICE_URL,
            "minio_endpoint": settings.MINIO_ENDPOINT,
            "db_host": f"{settings.DB_HOST}:{settings.DB_PORT}",
        }
    }
