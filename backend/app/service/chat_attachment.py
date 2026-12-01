"""Kiểm tra file đính kèm của chat trước khi lưu lên MinIO.

Không tin tên file, phần mở rộng hay MIME do client gửi: loại file được xác định
theo phần mở rộng trong danh sách cho phép, rồi đối chiếu MIME khai báo và chữ ký
nội dung thật (Pillow cho ảnh, magic bytes cho audio, cấu trúc PDF/DOCX).
"""
import io
from dataclasses import dataclass
from pathlib import PurePosixPath

from PIL import Image, ImageOps

from app.config.config import settings
from app.service.chat_policy import ChatError
from app.service.media_storage_service import MediaStorageService, MediaValidationError
from app.utils.text import strip_control_chars

DOCUMENT_MAX_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class AttachmentRule:
    file_type: str  # image | audio | file
    max_bytes: int


def _rules() -> dict[str, AttachmentRule]:
    image = AttachmentRule("image", settings.media_image_max_bytes)
    audio = AttachmentRule("audio", settings.media_audio_max_bytes)
    document = AttachmentRule("file", DOCUMENT_MAX_BYTES)
    return {
        ".jpg": image, ".jpeg": image, ".png": image, ".webp": image,
        # .webm: định dạng ghi âm mặc định của Chrome/Edge/Firefox (MediaRecorder).
        ".mp3": audio, ".wav": audio, ".m4a": audio, ".ogg": audio, ".webm": audio,
        ".pdf": document, ".docx": document,
    }


ATTACHMENT_RULES = _rules()
ALLOWED_EXTENSIONS = tuple(sorted(ATTACHMENT_RULES))
MAX_ATTACHMENT_BYTES = max(rule.max_bytes for rule in ATTACHMENT_RULES.values())
_IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


@dataclass(frozen=True)
class ValidatedAttachment:
    file_name: str  # tên hiển thị đã làm sạch (KHÔNG dùng làm object key)
    extension: str
    file_type: str
    mime_type: str
    data: bytes


def display_name(filename: str | None, extension: str) -> str:
    name = strip_control_chars(filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or name in {".", ".."}:
        name = f"tep-dinh-kem{extension}"
    if len(name) > 255:
        name = name[: 255 - len(extension)] + extension
    return name


def strip_image_metadata(data: bytes, extension: str) -> bytes:
    """Mã hóa lại ảnh để loại bỏ EXIF/GPS (ảnh có thể do trẻ em chụp), giữ đúng chiều xoay."""
    with Image.open(io.BytesIO(data)) as image:
        if getattr(image, "is_animated", False):
            return data
        image = ImageOps.exif_transpose(image)
        output = io.BytesIO()
        image_format = _IMAGE_FORMATS[extension]
        if image_format == "JPEG":
            if image.mode not in {"RGB", "L"}:
                image = image.convert("RGB")
            image.save(output, "JPEG", quality=90, optimize=True)
        elif image_format == "PNG":
            image.save(output, "PNG", optimize=True)
        else:
            image.save(output, "WEBP", quality=90)
        return output.getvalue()


def validate_attachment(filename: str | None, declared_type: str | None, data: bytes) -> ValidatedAttachment:
    extension = PurePosixPath(strip_control_chars(filename or "").replace("\\", "/")).suffix.lower()
    rule = ATTACHMENT_RULES.get(extension)
    if rule is None:
        raise ChatError(
            "Định dạng file không được hỗ trợ. Chỉ nhận ảnh (JPG, PNG, WEBP), "
            "âm thanh (MP3, WAV, M4A, OGG, WEBM) và tài liệu (PDF, DOCX).",
            415,
            "UNSUPPORTED_FILE_TYPE",
        )
    if not data:
        raise ChatError("File không được để trống.", 400, "EMPTY_FILE")
    if len(data) > rule.max_bytes:
        limit_mb = rule.max_bytes // (1024 * 1024)
        raise ChatError(f"File vượt quá dung lượng cho phép ({limit_mb} MB).", 413, "FILE_TOO_LARGE")

    try:
        if rule.file_type == "file":
            mime_type = MediaStorageService.validate_document(data, extension, declared_type)
        else:
            mime_type = MediaStorageService.validate_media(data, extension, declared_type, rule.file_type)
            if rule.file_type == "image":
                data = strip_image_metadata(data, extension)
    except MediaValidationError as error:
        raise ChatError(
            "Nội dung file không hợp lệ hoặc không khớp với định dạng khai báo.",
            400,
            "INVALID_FILE",
        ) from error
    return ValidatedAttachment(
        file_name=display_name(filename, extension),
        extension=extension,
        file_type=rule.file_type,
        mime_type=mime_type,
        data=data,
    )
