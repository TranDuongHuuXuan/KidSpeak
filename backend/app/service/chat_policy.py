"""Ma trận phân quyền nhắn tin — logic thuần, không truy cập DB.

| Người gửi | Người nhận | Tạo hội thoại                       | Gửi tin trong hội thoại đã có          |
|-----------|------------|-------------------------------------|----------------------------------------|
| ADMIN     | EXPERT     | Được                                | Được                                   |
| ADMIN     | STUDENT    | Được                                | Được                                   |
| EXPERT    | ADMIN      | Được                                | Được                                   |
| EXPERT    | STUDENT    | Chỉ học sinh có trong student_teachers | Có liên kết, hoặc học sinh đã khởi tạo |
| STUDENT   | EXPERT     | Được (mọi Expert đang hoạt động)    | Được                                   |
| STUDENT   | ADMIN      | KHÔNG                               | Chỉ khi Admin đã khởi tạo hội thoại    |
"""
from datetime import datetime, timedelta

from app.core.roles import ADMIN_ROLE_NAME, EXPERT_ROLE_NAME, STUDENT_ROLE_NAME
from app.core.security import normalize_role_name
from app.models.conversation import (
    CONVERSATION_ADMIN_EXPERT,
    CONVERSATION_ADMIN_STUDENT,
    CONVERSATION_EXPERT_STUDENT,
)

RECALL_WINDOW = timedelta(hours=1)

_PAIR_TYPES = {
    frozenset({ADMIN_ROLE_NAME, EXPERT_ROLE_NAME}): CONVERSATION_ADMIN_EXPERT,
    frozenset({ADMIN_ROLE_NAME, STUDENT_ROLE_NAME}): CONVERSATION_ADMIN_STUDENT,
    frozenset({EXPERT_ROLE_NAME, STUDENT_ROLE_NAME}): CONVERSATION_EXPERT_STUDENT,
}

# Role mà mỗi role được phép tìm kiếm / chủ động nhắn tin.
_CONTACT_ROLES = {
    ADMIN_ROLE_NAME: (EXPERT_ROLE_NAME, STUDENT_ROLE_NAME),
    EXPERT_ROLE_NAME: (ADMIN_ROLE_NAME, STUDENT_ROLE_NAME),
    STUDENT_ROLE_NAME: (EXPERT_ROLE_NAME,),
}


class ChatError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 400,
        code: str = "CHAT_ERROR",
        retry_after: float | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.retry_after = retry_after


def rate_limited(retry_after: float) -> ChatError:
    return ChatError(
        "Bạn thao tác quá nhanh. Vui lòng thử lại sau giây lát.",
        429,
        "RATE_LIMITED",
        retry_after=round(retry_after, 2),
    )


def role_of(user) -> str | None:
    return normalize_role_name(user.role.name if getattr(user, "role", None) else None)


def conversation_type_for(role_a: str | None, role_b: str | None) -> str | None:
    if not role_a or not role_b or role_a == role_b:
        return None
    return _PAIR_TYPES.get(frozenset({role_a, role_b}))


def contact_roles(role: str | None) -> tuple[str, ...]:
    return _CONTACT_ROLES.get(role, ())


def ensure_can_initiate(initiator_role: str | None, target_role: str | None, *, has_teaching_link: bool) -> str:
    """Kiểm tra quyền tạo hội thoại MỚI; trả về conversation_type."""
    conversation_type = conversation_type_for(initiator_role, target_role)
    if conversation_type is None:
        raise ChatError("Bạn không thể nhắn tin với người dùng này.", 403, "CHAT_PAIR_NOT_ALLOWED")
    if initiator_role == STUDENT_ROLE_NAME and target_role == ADMIN_ROLE_NAME:
        raise ChatError(
            "Học sinh không thể chủ động nhắn tin cho Quản trị viên.",
            403,
            "STUDENT_CANNOT_INITIATE_ADMIN",
        )
    if initiator_role == EXPERT_ROLE_NAME and target_role == STUDENT_ROLE_NAME and not has_teaching_link:
        raise ChatError(
            "Bạn chỉ có thể nhắn tin cho học sinh thuộc lớp/khóa học của mình.",
            403,
            "STUDENT_NOT_ASSIGNED",
        )
    return conversation_type


def ensure_can_send(
    *,
    sender_role: str | None,
    peer_role: str | None,
    peer_id: int,
    conversation_type: str,
    created_by: int | None,
    has_teaching_link: bool,
) -> None:
    """Kiểm tra quyền gửi tin trong hội thoại đã tồn tại (kiểm tra lại mỗi lần gửi)."""
    if conversation_type_for(sender_role, peer_role) != conversation_type:
        # Role đã thay đổi so với lúc tạo hội thoại → không còn hợp lệ.
        raise ChatError("Bạn không thể nhắn tin với người dùng này.", 403, "CHAT_PAIR_NOT_ALLOWED")
    if sender_role == STUDENT_ROLE_NAME and peer_role == ADMIN_ROLE_NAME and created_by != peer_id:
        raise ChatError(
            "Học sinh chỉ có thể trả lời Quản trị viên trong cuộc trò chuyện do Quản trị viên khởi tạo.",
            403,
            "STUDENT_CANNOT_INITIATE_ADMIN",
        )
    if (
        sender_role == EXPERT_ROLE_NAME
        and peer_role == STUDENT_ROLE_NAME
        and not has_teaching_link
        and created_by != peer_id
    ):
        raise ChatError(
            "Bạn chỉ có thể nhắn tin cho học sinh thuộc lớp/khóa học của mình.",
            403,
            "STUDENT_NOT_ASSIGNED",
        )


def ensure_can_recall(*, sender_id: int, user_id: int, created_at: datetime, is_recalled: bool, now: datetime) -> None:
    if sender_id != user_id:
        raise ChatError("Bạn chỉ có thể thu hồi tin nhắn của chính mình.", 403, "NOT_MESSAGE_OWNER")
    if is_recalled:
        raise ChatError("Tin nhắn đã được thu hồi trước đó.", 409, "MESSAGE_ALREADY_RECALLED")
    if now - created_at > RECALL_WINDOW:
        raise ChatError("Chỉ có thể thu hồi tin nhắn trong vòng 1 giờ sau khi gửi.", 409, "RECALL_WINDOW_EXPIRED")
