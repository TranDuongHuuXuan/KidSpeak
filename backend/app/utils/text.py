import re

# Ký tự điều khiển C0/C1 (trừ tab, xuống dòng) — PostgreSQL từ chối NUL và
# các ký tự còn lại không có ý nghĩa hiển thị, dễ bị dùng để phá giao diện.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def strip_control_chars(value: str) -> str:
    """Chuẩn hóa xuống dòng về \\n và loại bỏ ký tự điều khiển không in được."""
    return _CONTROL_CHARS.sub("", value.replace("\r\n", "\n").replace("\r", "\n"))
