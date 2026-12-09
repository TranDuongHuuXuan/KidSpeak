from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.logger import logger
from app.core.security import get_current_user, normalize_role_name
from app.schemas.auth_schema import GoogleLoginSchema, RegisterSchema, LoginSchema, LoginResponseSchema
from app.schemas.base_schema import DataResponse
from app.schemas.user_schema import UserProfileUpdateSchema, UserSchema
from app.models.user import User
from app.service.auth_service import (
    AuthService,
    AccountDisabledError,
    GoogleAccountPasswordLoginError,
    InactiveAccountError,
    InvalidCredentialsError,
    RegistrationConflictError,
)
from app.service.auth_service import AuthService
from app.service.system_settings_service import system_settings_service
from app.service.google_auth_service import GoogleAuthError, google_auth_service

auth_router = APIRouter(prefix="/auth", tags=["Auth"])


# ─── Đăng ký ─────────────────────────────────────────────────────────────────
@auth_router.post(
    "/register",
    response_model=DataResponse[UserSchema],
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký tài khoản mới",
    description=(
        "Nhận thông tin đăng ký, kiểm tra email đã tồn tại, "
        "lưu người dùng vào database với role STUDENT và kích hoạt tài khoản ngay lập tức."
    ),
)
async def register(
    data: RegisterSchema,
    db: Session = Depends(get_db),
):
    config = system_settings_service.safe_config(db)
    blocked = system_settings_service.registration_blocked(config)
    if blocked:
        status_code = blocked.pop("status")
        return JSONResponse(status_code=status_code, content={"success": False, **blocked})
    min_length = system_settings_service.password_min_length(config)
    if len(data.password) < min_length:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"success": False, "message": f"Mật khẩu cần có ít nhất {min_length} ký tự."},
        )

    try:
        user = await AuthService.register_user(db, data)

        return DataResponse.custom_response(
            data=user,
            code="201",
            message="Đăng ký tài khoản thành công.",
        )

    except RegistrationConflictError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        )

    except IntegrityError as e:
        db.rollback()
        err_msg = str(e.orig).lower() if e.orig else ""
        if "email" in err_msg or "ix_users_email" in err_msg:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email này đã được đăng ký.",
            )
        logger.error("Database error while registering an account.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể tạo tài khoản lúc này. Vui lòng thử lại sau.",
        )

    except Exception:
        db.rollback()
        logger.error("Unexpected error while registering an account.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể tạo tài khoản lúc này. Vui lòng thử lại sau.",
        )

@auth_router.post(
    "/login",
    response_model=DataResponse[LoginResponseSchema],
    status_code=status.HTTP_200_OK,
)
async def login(
    data: LoginSchema,
    db: Session = Depends(get_db)
):
    try:
        config = system_settings_service.safe_config(db)
        result = AuthService.login_user(db, data, system_settings_service.session_minutes(config))
        blocked = system_settings_service.login_blocked(config, result.user_principal.role_name)
        if blocked:
            status_code = blocked.pop("status")
            return JSONResponse(status_code=status_code, content={"success": False, **blocked})

        return DataResponse.custom_response(
            data=result,
            code="200",
            message="Login successfully"
        )

    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không chính xác.",
        )

    except GoogleAccountPasswordLoginError:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "success": False,
                "code": "GOOGLE_ACCOUNT",
                "message": "Tài khoản này được tạo bằng Google. Vui lòng bấm «Đăng nhập với Google».",
            },
        )

    except AccountDisabledError:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "success": False,
                "code": "ACCOUNT_DISABLED",
                "message": "Tài khoản của quý khách đã bị khóa. Vui lòng liên hệ bộ phận hỗ trợ để được giải quyết.",
            },
        )

    except InactiveAccountError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản chưa được cấp quyền hợp lệ.",
        )

    except Exception:
        logger.error("Unexpected error while authenticating an account.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể đăng nhập lúc này. Vui lòng thử lại sau.",
        )


@auth_router.post(
    "/google",
    response_model=DataResponse[LoginResponseSchema],
    status_code=status.HTTP_200_OK,
    summary="Đăng nhập / đăng ký bằng Google",
    description=(
        "Nhận ID token từ nút Sign in with Google, xác minh với Google rồi đăng nhập. "
        "Email mới → tạo tài khoản học sinh; email đã có tài khoản mật khẩu → 409 EMAIL_EXISTS."
    ),
)
def login_with_google(data: GoogleLoginSchema, request: Request, db: Session = Depends(get_db)):
    client_key = request.client.host if request.client else ""
    try:
        result = google_auth_service.login(db, data.credential, client_key)
    except GoogleAuthError as error:
        headers = {"Retry-After": "60"} if error.status_code == 429 else None
        return JSONResponse(
            status_code=error.status_code,
            content={"success": False, "code": error.code, "message": error.message, **error.extra},
            headers=headers,
        )
    except Exception:
        db.rollback()
        logger.error("Unexpected error while signing in with Google.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể đăng nhập bằng Google lúc này. Vui lòng thử lại sau.",
        )

    user_principal = UserSchema.model_validate(result["user"]).model_copy(update={"role_name": result["role_name"]})
    return DataResponse.custom_response(
        data=LoginResponseSchema(access_token=result["access_token"], user_principal=user_principal),
        code="201" if result["created"] else "200",
        message="Đã tạo tài khoản bằng Google." if result["created"] else "Login successfully",
    )


@auth_router.get(
    "/me",
    response_model=DataResponse[UserSchema],
    summary="Lấy tài khoản đang đăng nhập",
)
def get_me(current_user=Depends(get_current_user)):
    user = UserSchema.model_validate(current_user).model_copy(
        update={
            "role_name": normalize_role_name(
                current_user.role.name if current_user.role else None
            )
        }
    )
    return DataResponse(data=user)


@auth_router.patch(
    "/me",
    response_model=DataResponse[UserSchema],
    summary="Cập nhật hồ sơ tài khoản đang đăng nhập",
)
def update_me(
    data: UserProfileUpdateSchema,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài khoản.")

    changes = data.model_dump(exclude_unset=True)
    if {"specialty", "bio"} & changes.keys():
        role = normalize_role_name(user.role.name if user.role else None)
        if role != "EXPERT":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Chỉ giảng viên mới cập nhật được chuyên môn và giới thiệu.",
            )
        for field in ("specialty", "bio"):
            if field in changes:
                value = (changes[field] or "").strip()
                setattr(user, field, value or None)
    if "full_name" in changes and changes["full_name"] is not None:
        user.full_name = changes["full_name"].strip()
    if "date_of_birth" in changes:
        birth_date = changes["date_of_birth"]
        user.date_of_birth = datetime.combine(birth_date, datetime.min.time()) if birth_date else None

    try:
        db.commit()
        db.refresh(user)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể cập nhật hồ sơ lúc này.",
        )

    result = UserSchema.model_validate(user).model_copy(
        update={
            "role_name": normalize_role_name(user.role.name if user.role else None)
        }
    )
    return DataResponse(data=result, message="Đã cập nhật hồ sơ.")
