from app.service.media_storage_service import MediaNotFoundError, MediaStorageError, media_storage_service


def resolve_avatar_url(user_id: int, avatar: str | None) -> str | None:
    """Trả URL hiển thị avatar; chỉ ký URL cho object nằm trong thư mục avatar của chính user."""
    if not avatar:
        return None
    if avatar.startswith(("https://", "http://", "data:")):
        return avatar
    if not avatar.startswith(f"users/avatars/{user_id}/"):
        return None
    try:
        return media_storage_service.get_file_url(avatar)
    except (MediaNotFoundError, MediaStorageError):
        return None
