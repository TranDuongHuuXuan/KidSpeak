from fastapi import HTTPException, Request
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.database import SessionLocal
from app.core.security import normalize_role_name, resolve_current_user
from app.service.system_settings_service import system_settings_service

async def authenticate_user(request: Request):
    auth_header = request.headers.get("Authorization")
    scheme, separator, token = auth_header.partition(" ") if auth_header else ("", "", "")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    db: Session = SessionLocal()
    try:
        request.state.user = resolve_current_user(token.strip(), db)
    finally:
        db.close()


class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, api_prefix: str = "", session_factory=None):
        super().__init__(app)
        self.__api_prefix = api_prefix.rstrip("/")
        self.__session_factory = session_factory or SessionLocal
        self.__exact_path_rules = self.process_path_rules(
            self.__disable_auth_paths,
            api_prefix=api_prefix,
        )
        self.__prefix_path_rules = self.process_path_rules(
            self.__prefix_paths,
            api_prefix=api_prefix,
        )

        for path in self.__swagger_paths:
            self.__exact_path_rules[path] = None

    __disable_auth_paths = [
        "/auth/resend-code",
        "/auth/verify-email",
        "/auth/login",
        "/auth/register",  
        "/demo",
        "/auth/google",
        "/auth/forgot-password/send-code",
        "/auth/forgot-password/verify",
        "/auth/forgot-password/reset",
        "/payment/vnpay/return",
        "/payment/vnpay/ipn",
        "/payment/vnpay/status",
        "/payment/create-payment",
        "/products/flash-sale",
        "/health",
        "/system/status",
        "/"
    ]

    __prefix_paths = [
        ("/guest/", ["GET", "POST"]),  # học thử cho khách
        ("/brands/logo/", ["GET"]),
        ("/products", ["GET"]),
        ("/brands", ["GET"]),
    ]

    __swagger_paths = ["/docs", "/redoc", "/openapi.json"]

    @staticmethod
    def process_path_rules(paths, api_prefix: str = ""):
        """
        Xử lý danh sách paths thành dictionary rules.
        Tự động thêm cả path có và không có API_PREFIX để hỗ trợ cả 2 trường hợp.
        
        Args:
            paths: List các path hoặc tuple (path, [methods])
            api_prefix: API path prefix to include in the bypass rules
        
        Returns:
            dict: {path: set(methods) hoặc None}
                - None nghĩa là bypass tất cả methods
                - set(methods) nghĩa là chỉ bypass các methods trong set
        """
        rules = {}
        for item in paths:
            if isinstance(item, str):
                # Path đơn giản: bypass tất cả methods
                # Thêm cả path có và không có prefix
                rules[item] = None  # Path gốc (không có prefix)
                if api_prefix:
                    path_with_prefix = api_prefix.rstrip("/") + item
                    rules[path_with_prefix] = None  # Path có prefix
            elif isinstance(item, tuple) and len(item) == 2:
                # Path với methods cụ thể: (path, [methods])
                path_str, method = item
                methods_set = set(method) if method else None
                # Thêm cả path có và không có prefix
                rules[path_str] = methods_set  # Path gốc (không có prefix)
                if api_prefix:
                    path_with_prefix = api_prefix.rstrip("/") + path_str
                    rules[path_with_prefix] = methods_set  # Path có prefix
        return rules

    def should_bypass_auth(self, path: str, method: str) -> bool:
        if path in self.__exact_path_rules:
            methods = self.__exact_path_rules[path]
            bypass = methods is None or method in methods
            if bypass:
                return True

        for prefix, methods in self.__prefix_path_rules.items():
            if path.rstrip("/").startswith(prefix.rstrip("/")):
                if methods is None or method in methods:
                    return True

        return False

    def check_system_access(self, user, path: str, method: str) -> dict | None:
        """Bảo trì toàn hệ thống / chức năng đang bảo trì hoặc bị tắt (Admin luôn được bỏ qua)."""
        role = normalize_role_name(user.role.name if getattr(user, "role", None) else None)
        if role == "ADMIN":
            return None
        if self.__api_prefix and path.startswith(self.__api_prefix + "/"):
            path = path[len(self.__api_prefix):]
        config = system_settings_service.get_cached_config(self.__session_factory)
        return system_settings_service.check_access(config, role, path, method)

    async def dispatch(self, request: Request, call_next):
        try:
            path = request.url.path
            method = request.method
            
            # Always bypass authentication for OPTIONS requests (CORS preflight)
            if method == "OPTIONS":
                return await call_next(request)
            
            if not self.should_bypass_auth(path, method):
                await authenticate_user(request)
                blocked = self.check_system_access(request.state.user, path, method)
                if blocked:
                    status_code = blocked.pop("status")
                    return JSONResponse(status_code=status_code, content={"success": False, **blocked})

            return await call_next(request)

        except HTTPException as e:
            if isinstance(e.detail, dict) and e.detail.get("code") == "ACCOUNT_DISABLED":
                return JSONResponse(
                    status_code=e.status_code,
                    content={"success": False, **e.detail},
                    headers=e.headers,
                )
            return JSONResponse(
                status_code=e.status_code,
                content={"detail": e.detail},
                headers=e.headers,
            )
