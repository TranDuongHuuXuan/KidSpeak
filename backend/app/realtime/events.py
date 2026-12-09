"""Tên event và envelope thống nhất cho WebSocket chat.

Mọi event có dạng:
    {"event": str, "data": dict, "timestamp": ISO-8601 UTC,
     "conversation_id"?: int, "message_id"?: int, "request_id"?: str}
"""
from typing import Any

from app.utils.datetime_utils import iso, utcnow

# Connection
CONNECTED = "connected"
ERROR = "error"
PONG = "pong"

# Client → Server
AUTH = "auth"
PING = "ping"
MESSAGE_SEND = "message.send"
TYPING_START = "typing.start"
TYPING_STOP = "typing.stop"
CONVERSATION_READ = "conversation.read"
PRESENCE_QUERY = "presence.query"

# Server → Client
MESSAGE_ACK = "message.ack"
MESSAGE_NEW = "message.new"
MESSAGE_UPDATED = "message.updated"
MESSAGE_RECALLED = "message.recalled"
MESSAGE_DELETED = "message.deleted"
MESSAGE_READ = "message.read"
CONVERSATION_DELIVERED = "conversation.delivered"  # watermark "đã nhận" của một thành viên
USER_ONLINE = "user.online"
USER_OFFLINE = "user.offline"
USER_PRESENCE = "user.presence"
CONVERSATION_CREATED = "conversation.created"
CONVERSATION_UPDATED = "conversation.updated"

# Mã đóng kết nối (4000–4999 dành cho ứng dụng)
CLOSE_UNAUTHORIZED = 4401
CLOSE_FORBIDDEN = 4403
CLOSE_IDLE_TIMEOUT = 4408
CLOSE_UNAVAILABLE = 4503  # Tin nhắn bị Admin tắt / bảo trì → client dừng kết nối nhưng KHÔNG đăng xuất
CLOSE_RATE_LIMITED = 4429  # gửi frame dồn dập hoặc mở quá nhiều kết nối
CLOSE_MESSAGE_TOO_BIG = 1009


def make_event(
    event: str,
    data: dict[str, Any] | None = None,
    *,
    conversation_id: int | None = None,
    message_id: int | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"event": event, "data": data or {}, "timestamp": iso(utcnow())}
    if conversation_id is not None:
        payload["conversation_id"] = conversation_id
    if message_id is not None:
        payload["message_id"] = message_id
    if request_id is not None:
        payload["request_id"] = request_id
    return payload


def error_event(
    code: str,
    message: str,
    request_id: str | None = None,
    retry_after: float | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {"code": code, "message": message}
    if retry_after is not None:
        data["retry_after"] = retry_after
    return make_event(ERROR, data, request_id=request_id)
