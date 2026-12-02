"""Kiểm tra file học liệu trước khi lưu lên MinIO.

Không tin tên file hay MIME do client gửi: chỉ nhận phần mở rộng trong danh sách cho
phép của từng loại học liệu, rồi kiểm tra chữ ký nội dung thật. MIME lưu vào DB là
MIME chuẩn của phần mở rộng (không lấy từ client).
"""
import io
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from app.config.config import settings
from app.service.media_storage_service import (
    AUDIO_TYPES,
    IMAGE_TYPES,
    MediaStorageService,
    MediaValidationError,
)
from app.utils.text import strip_control_chars

MB = 1024 * 1024

RESOURCE_TYPES = ("DOCUMENT", "SPREADSHEET", "IMAGE", "VIDEO", "AUDIO", "ARCHIVE")

# Phần mở rộng → MIME chuẩn, theo từng loại học liệu
_EXTENSIONS = {
    "DOCUMENT": {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".txt": "text/plain",
    },
    "SPREADSHEET": {
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
        ".csv": "text/csv",
    },
    "IMAGE": {ext: mime for ext, (mime, _fmt) in IMAGE_TYPES.items()},
    "VIDEO": {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"},
    "AUDIO": {ext: mime for ext, (mime, _fmt) in AUDIO_TYPES.items()},
    "ARCHIVE": {".zip": "application/zip"},
}


def max_bytes_for(resource_type: str) -> int:
    return {
        "DOCUMENT": 20 * MB,
        "SPREADSHEET": 20 * MB,
        "IMAGE": settings.media_image_max_bytes,
        "VIDEO": 100 * MB,
        "AUDIO": settings.media_audio_max_bytes,
        "ARCHIVE": 100 * MB,
    }[resource_type]


def allowed_extensions(resource_type: str) -> tuple[str, ...]:
    return tuple(sorted(_EXTENSIONS[resource_type]))


class ResourceFileError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedResourceFile:
    extension: str
    mime_type: str
    data: bytes


def file_extension(filename: str | None) -> str:
    name = strip_control_chars(filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    return PurePosixPath(name).suffix.lower()


def _is_plain_text(data: bytes) -> bool:
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8-sig")
        return True
    except UnicodeDecodeError:
        return False


def _zip_names(data: bytes) -> list[str] | None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return archive.namelist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return None


def _signature_ok(resource_type: str, extension: str, mime: str, data: bytes) -> bool:
    try:
        if resource_type == "IMAGE":
            MediaStorageService.validate_media(data, extension, mime, "image")
            return True
        if resource_type == "AUDIO":
            MediaStorageService.validate_media(data, extension, mime, "audio")
            return True
        if extension in {".pdf", ".docx", ".xlsx", ".xls"}:
            MediaStorageService.validate_document(data, extension, mime)
            return True
    except MediaValidationError:
        return False

    if extension in {".txt", ".csv"}:
        return _is_plain_text(data)
    if extension == ".pptx":
        names = _zip_names(data)
        return bool(names) and "[Content_Types].xml" in names and "ppt/presentation.xml" in names
    if extension in {".mp4", ".mov"}:
        return len(data) > 12 and data[4:8] == b"ftyp"
    if extension == ".webm":
        return data.startswith(bytes.fromhex("1A45DFA3"))
    if extension == ".zip":
        return _zip_names(data) is not None
    return False


def validate_resource_file(resource_type: str, filename: str | None, data: bytes) -> ValidatedResourceFile:
    if resource_type not in _EXTENSIONS:
        raise ResourceFileError("Loại học liệu không hợp lệ.")
    extension = file_extension(filename)
    mime = _EXTENSIONS[resource_type].get(extension)
    if mime is None:
        allowed = ", ".join(ext.lstrip(".").upper() for ext in allowed_extensions(resource_type))
        raise ResourceFileError(f"Định dạng file không phù hợp. Chỉ nhận: {allowed}.", 415)
    if not data:
        raise ResourceFileError("File không được để trống.")
    limit = max_bytes_for(resource_type)
    if len(data) > limit:
        raise ResourceFileError(f"File vượt quá dung lượng cho phép ({limit // MB} MB).", 413)
    if not _signature_ok(resource_type, extension, mime, data):
        raise ResourceFileError("Nội dung file không hợp lệ hoặc không khớp với định dạng.")
    return ValidatedResourceFile(extension=extension, mime_type=mime, data=data)
