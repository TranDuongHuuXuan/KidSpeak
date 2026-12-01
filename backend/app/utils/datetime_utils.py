from datetime import datetime, timezone


def utcnow() -> datetime:
    """UTC dạng naive — đúng convention lưu thời gian của dự án."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(value: datetime | None) -> str | None:
    """Thời gian lưu dạng UTC naive → ISO 8601 có hậu tố Z để client hiểu đúng múi giờ."""
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value.isoformat(timespec="milliseconds") + "Z"
