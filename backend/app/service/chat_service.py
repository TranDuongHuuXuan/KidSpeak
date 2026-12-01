import base64
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.rate_limiter import RateLimiter

from app.core.roles import (
    ADMIN_ROLE_ID,
    ADMIN_ROLE_NAME,
    EXPERT_ROLE_ID,
    EXPERT_ROLE_NAME,
    STUDENT_ROLE_ID,
    STUDENT_ROLE_NAME,
)
from app.models.conversation import Conversation, direct_key_for
from app.models.conversation_participant import ConversationParticipant
from app.config.config import settings
from app.models.message import MESSAGE_TEXT, Message
from app.models.message_attachment import MessageAttachment
from app.models.message_hidden import MessageHidden
from app.models.user import User
from app.repository.chat_repository import ChatRepository, chat_repository
from app.service import chat_policy as policy
from app.service.chat_attachment import validate_attachment
from app.service.chat_policy import ChatError
from app.service.media_storage_service import (
    MediaNotFoundError,
    MediaStorageError,
    MediaStorageService,
    media_storage_service,
)
from app.utils.avatar_url import resolve_avatar_url
from app.utils.datetime_utils import iso, utcnow
from app.utils.text import strip_control_chars

_ROLE_IDS = {
    ADMIN_ROLE_NAME: ADMIN_ROLE_ID,
    EXPERT_ROLE_NAME: EXPERT_ROLE_ID,
    STUDENT_ROLE_NAME: STUDENT_ROLE_ID,
}
PREVIEW_LENGTH = 120
logger = logging.getLogger(__name__)


@dataclass
class ChatRateLimits:
    """Giới hạn theo user, dùng chung cho REST và WebSocket."""

    send_message: RateLimiter = field(default_factory=lambda: RateLimiter(10, 10))
    create_conversation: RateLimiter = field(default_factory=lambda: RateLimiter(20, 60))
    search: RateLimiter = field(default_factory=lambda: RateLimiter(30, 60))

    def reset(self) -> None:
        for limiter in (self.send_message, self.create_conversation, self.search):
            limiter.reset()


def _not_found() -> ChatError:
    # 404 thay vì 403 để không tiết lộ hội thoại có tồn tại hay không.
    return ChatError("Không tìm thấy cuộc trò chuyện.", 404, "CONVERSATION_NOT_FOUND")


class ChatService:
    def __init__(
        self,
        repository: ChatRepository = chat_repository,
        avatar_resolver: Callable[[int, str | None], str | None] = resolve_avatar_url,
        limits: ChatRateLimits | None = None,
        storage: MediaStorageService = media_storage_service,
    ):
        self.repository = repository
        self.avatar_resolver = avatar_resolver
        self.limits = limits or ChatRateLimits()
        self.storage = storage

    @staticmethod
    def _throttle(limiter: RateLimiter, user_id: int) -> None:
        retry_after = limiter.check(str(user_id))
        if retry_after is not None:
            raise policy.rate_limited(retry_after)

    # ── Serialization ────────────────────────────────────────────────────────
    def user_data(self, user: User) -> dict:
        return {
            "id": user.id,
            "full_name": user.full_name,
            "role": policy.role_of(user),
            "avatar": self.avatar_resolver(user.id, user.avatar),
            "is_active": bool(user.is_active),
        }

    def attachment_data(self, attachment) -> dict:
        # Ký URL cục bộ (không gọi MinIO) để danh sách tin nhắn không phát sinh N request.
        # URL hết hạn sau MEDIA_URL_EXPIRY_SECONDS; client lấy lại qua /attachments/{id}/url.
        try:
            url = self.storage.sign_url(attachment.object_key, attachment.file_name)
        except Exception:
            url = None
        return {
            "id": attachment.id,
            "file_name": attachment.file_name,
            "file_type": attachment.file_type,
            "mime_type": attachment.mime_type,
            "file_size": attachment.file_size,
            "duration": attachment.duration,
            "url": url,
        }

    @staticmethod
    def preview_data(message: Message | None) -> dict | None:
        if message is None:
            return None
        content = None
        if not message.is_recalled and message.content:
            content = message.content[:PREVIEW_LENGTH]
        return {
            "id": message.id,
            "sender_id": message.sender_id,
            "message_type": message.message_type,
            "content": content,
            "is_recalled": bool(message.is_recalled),
            "created_at": iso(message.created_at),
        }

    def message_data(self, message: Message) -> dict:
        recalled = bool(message.is_recalled)
        return {
            "id": message.id,
            "conversation_id": message.conversation_id,
            "sender_id": message.sender_id,
            "message_type": message.message_type,
            "content": None if recalled else message.content,
            "client_message_id": message.client_message_id,
            "reply_to": self.preview_data(message.reply_to) if message.reply_to_message_id else None,
            "attachments": [] if recalled else [self.attachment_data(item) for item in message.attachments],
            "is_recalled": recalled,
            "recalled_at": iso(message.recalled_at),
            "created_at": iso(message.created_at),
            "updated_at": iso(message.updated_at),
        }

    # ── Helpers ──────────────────────────────────────────────────────────────
    def _require_participant(self, db: Session, user_id: int, conversation_id: int):
        conversation = self.repository.get_conversation(db, conversation_id)
        if conversation is None:
            raise _not_found()
        participant = self.repository.get_participant(db, conversation_id, user_id)
        if participant is None or not participant.is_active:
            raise _not_found()
        return conversation, participant

    def _peer_participant(self, db: Session, conversation_id: int, user_id: int) -> ConversationParticipant:
        for participant in self.repository.get_participants(db, conversation_id):
            if participant.user_id != user_id:
                return participant
        raise _not_found()

    def _teaching_link(self, db: Session, role_a: str | None, id_a: int, role_b: str | None, id_b: int) -> bool:
        if role_a == EXPERT_ROLE_NAME and role_b == STUDENT_ROLE_NAME:
            return self.repository.has_teaching_link(db, id_a, id_b)
        if role_b == EXPERT_ROLE_NAME and role_a == STUDENT_ROLE_NAME:
            return self.repository.has_teaching_link(db, id_b, id_a)
        return False

    def _check_send(self, db: Session, sender: User, conversation: Conversation, peer: User) -> None:
        if not conversation.is_active:
            raise ChatError("Cuộc trò chuyện đã bị đóng.", 409, "CONVERSATION_CLOSED")
        if not peer.is_active:
            raise ChatError("Người nhận đang bị khóa tài khoản; không thể gửi tin nhắn.", 409, "RECIPIENT_INACTIVE")
        sender_role, peer_role = policy.role_of(sender), policy.role_of(peer)
        policy.ensure_can_send(
            sender_role=sender_role,
            peer_role=peer_role,
            peer_id=peer.id,
            conversation_type=conversation.conversation_type,
            created_by=conversation.created_by,
            has_teaching_link=self._teaching_link(db, sender_role, sender.id, peer_role, peer.id),
        )

    def _send_permission(self, db: Session, user: User, conversation: Conversation, peer: User) -> dict:
        try:
            self._check_send(db, user, conversation, peer)
            return {"can_send": True, "reason": None, "reason_code": None}
        except ChatError as error:
            return {"can_send": False, "reason": str(error), "reason_code": error.code}

    def conversation_data(
        self,
        db: Session,
        user: User,
        conversation: Conversation,
        me: ConversationParticipant,
        peer_participant: ConversationParticipant,
        unread_count: int,
        include_permission: bool = False,
    ) -> dict:
        peer = peer_participant.user
        data = {
            "id": conversation.id,
            "conversation_type": conversation.conversation_type,
            "created_by": conversation.created_by,
            "is_active": bool(conversation.is_active),
            "created_at": iso(conversation.created_at),
            "updated_at": iso(conversation.updated_at),
            "last_message_at": iso(conversation.last_message_at),
            "last_message": self.preview_data(conversation.last_message),
            "peer": self.user_data(peer),
            "unread_count": unread_count,
            "my_last_read_message_id": me.last_read_message_id,
            "peer_last_read_message_id": peer_participant.last_read_message_id,
            "peer_last_delivered_message_id": peer_participant.last_delivered_message_id,
            "is_muted": bool(me.is_muted),
        }
        if include_permission:
            data["permission"] = self._send_permission(db, user, conversation, peer)
        return data

    # ── Contacts ─────────────────────────────────────────────────────────────
    def list_contacts(
        self, db: Session, user: User, role: str | None, search: str | None, page: int, page_size: int
    ) -> dict:
        my_role = policy.role_of(user)
        allowed = policy.contact_roles(my_role)
        wanted = policy.normalize_role_name(role) if role else None
        if wanted and wanted not in allowed:
            raise ChatError("Bạn không thể tìm kiếm nhóm người dùng này.", 403, "CONTACT_ROLE_NOT_ALLOWED")
        role_names = (wanted,) if wanted else allowed
        users, total = self.repository.list_contacts(
            db,
            user.id,
            [_ROLE_IDS[name] for name in role_names],
            STUDENT_ROLE_ID,
            restrict_students_to_teacher=my_role == EXPERT_ROLE_NAME,
            search=search,
            offset=(page - 1) * page_size,
            limit=page_size,
        )
        keys = {item.id: direct_key_for(user.id, item.id) for item in users}
        conversation_ids = self.repository.conversation_ids_by_keys(db, list(keys.values()))
        items = [
            {**self.user_data(item), "conversation_id": conversation_ids.get(keys[item.id])}
            for item in users
        ]
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    # ── Conversations ────────────────────────────────────────────────────────
    def list_conversations(self, db: Session, user: User, search: str | None, page: int, page_size: int) -> dict:
        rows, total = self.repository.list_conversations(db, user.id, search, (page - 1) * page_size, page_size)
        unread = self.repository.unread_counts(db, user.id, [row[0].id for row in rows])
        items = []
        # peer_participant.user lấy từ identity map (peer đã được nạp cùng query), không phát sinh SQL.
        for conversation, me, peer_participant, _peer in rows:
            items.append(self.conversation_data(db, user, conversation, me, peer_participant, unread.get(conversation.id, 0)))
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    def get_conversation(self, db: Session, user: User, conversation_id: int) -> dict:
        conversation, me = self._require_participant(db, user.id, conversation_id)
        peer_participant = self._peer_participant(db, conversation_id, user.id)
        unread = self.repository.unread_counts(db, user.id, [conversation_id]).get(conversation_id, 0)
        return self.conversation_data(db, user, conversation, me, peer_participant, unread, include_permission=True)

    def create_conversation(
        self,
        db: Session,
        user: User,
        recipient_id: int,
        initial_message: str | None = None,
        client_message_id: str | None = None,
    ) -> dict:
        """Lấy hoặc tạo hội thoại 1-1; tùy chọn gửi kèm tin nhắn đầu tiên."""
        if recipient_id == user.id:
            raise ChatError("Bạn không thể nhắn tin cho chính mình.", 400, "CANNOT_MESSAGE_SELF")
        recipient = self.repository.get_user(db, recipient_id)
        if recipient is None or recipient.role is None:
            raise ChatError("Không tìm thấy người nhận.", 404, "USER_NOT_FOUND")

        key = direct_key_for(user.id, recipient.id)
        conversation = self.repository.get_by_direct_key(db, key)
        created = False
        if conversation is None:
            self._throttle(self.limits.create_conversation, user.id)
            if not recipient.is_active:
                raise ChatError("Người nhận đang bị khóa tài khoản.", 409, "RECIPIENT_INACTIVE")
            my_role, recipient_role = policy.role_of(user), policy.role_of(recipient)
            conversation_type = policy.ensure_can_initiate(
                my_role,
                recipient_role,
                has_teaching_link=self._teaching_link(db, my_role, user.id, recipient_role, recipient.id),
            )
            now = utcnow()
            conversation = Conversation(
                conversation_type=conversation_type,
                direct_key=key,
                created_by=user.id,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            conversation.participants = [
                ConversationParticipant(user_id=user.id, joined_at=now),
                ConversationParticipant(user_id=recipient.id, joined_at=now),
            ]
            db.add(conversation)
            try:
                db.commit()
                created = True
            except IntegrityError:
                # Hai người tạo cùng lúc → dùng hội thoại đã được tạo trước.
                db.rollback()
                conversation = self.repository.get_by_direct_key(db, key)
                if conversation is None:
                    raise

        conversation, me = self._require_participant(db, user.id, conversation.id)
        message = None
        if initial_message:
            message, _ = self.send_text_message(db, user, conversation.id, initial_message, client_message_id)
        detail = self.get_conversation(db, user, conversation.id)
        return {"conversation": detail, "message": message, "created": created}

    def set_conversation_active(self, db: Session, user: User, conversation_id: int, is_active: bool) -> dict:
        conversation, _ = self._require_participant(db, user.id, conversation_id)
        if policy.role_of(user) != ADMIN_ROLE_NAME:
            raise ChatError("Chỉ Quản trị viên được đóng/mở cuộc trò chuyện.", 403, "ADMIN_ONLY")
        conversation.is_active = is_active
        conversation.updated_at = utcnow()
        db.commit()
        return self.get_conversation(db, user, conversation_id)

    # ── Messages ─────────────────────────────────────────────────────────────
    def list_messages(
        self,
        db: Session,
        user: User,
        conversation_id: int,
        before_id: int | None,
        after_id: int | None,
        limit: int,
    ) -> dict:
        if before_id is not None and after_id is not None:
            raise ChatError("Chỉ dùng một trong hai tham số before_id hoặc after_id.", 400, "INVALID_CURSOR")
        self._require_participant(db, user.id, conversation_id)
        rows, has_more = self.repository.get_messages(db, conversation_id, user.id, before_id, after_id, limit)
        return {
            "items": [self.message_data(row) for row in rows],
            "has_more": has_more,
            "next_before_id": rows[0].id if rows and has_more and after_id is None else None,
            "next_after_id": rows[-1].id if rows and has_more and after_id is not None else None,
        }

    def send_text_message(
        self,
        db: Session,
        user: User,
        conversation_id: int,
        content: str,
        client_message_id: str | None = None,
        reply_to_message_id: int | None = None,
    ) -> tuple[dict, bool]:
        """Lưu tin nhắn văn bản. Trả về (message, created); created=False khi trùng client_message_id."""
        conversation, me, existing = self._prepare_send(
            db, user, conversation_id, client_message_id, reply_to_message_id
        )
        if existing is not None:
            return existing, False
        return self._persist_message(
            db, user, conversation, me,
            message_type=MESSAGE_TEXT,
            content=content,
            client_message_id=client_message_id,
            reply_to_message_id=reply_to_message_id,
        )

    def send_attachment_message(
        self,
        db: Session,
        user: User,
        conversation_id: int,
        *,
        filename: str | None,
        declared_type: str | None,
        data: bytes,
        caption: str | None = None,
        client_message_id: str | None = None,
        reply_to_message_id: int | None = None,
    ) -> tuple[dict, bool]:
        """Lưu tin nhắn kèm file: kiểm tra quyền → kiểm tra file → upload MinIO → commit.

        Object key do server sinh: chat/{conversation_id}/{message_id}/{uuid}{ext}.
        Nếu lưu DB thất bại, object vừa upload bị xóa để không để lại file mồ côi.
        """
        # Quyền được kiểm tra TRƯỚC khi xử lý nội dung file.
        conversation, me, existing = self._prepare_send(
            db, user, conversation_id, client_message_id, reply_to_message_id
        )
        if existing is not None:
            return existing, False
        attachment = validate_attachment(filename, declared_type, data)
        uploaded_keys: list[str] = []

        def upload(message: Message) -> None:
            object_key = f"chat/{conversation_id}/{message.id}/{uuid4().hex}{attachment.extension}"
            metadata = {
                "media-type": f"chat-{attachment.file_type}",
                "original-filename-b64": base64.urlsafe_b64encode(
                    attachment.file_name.encode("utf-8")
                ).decode("ascii"),
            }
            try:
                self.storage.put_bytes(object_key, attachment.data, attachment.mime_type, metadata)
            except MediaStorageError as error:
                raise ChatError(
                    "Không thể lưu file lúc này. Vui lòng thử lại.", 502, "UPLOAD_FAILED"
                ) from error
            uploaded_keys.append(object_key)
            message.attachments.append(MessageAttachment(
                file_name=attachment.file_name,
                object_key=object_key,
                file_type=attachment.file_type,
                mime_type=attachment.mime_type,
                file_size=len(attachment.data),
                created_at=message.created_at,
            ))

        try:
            result, created = self._persist_message(
                db, user, conversation, me,
                message_type=attachment.file_type,
                content=caption,
                client_message_id=client_message_id,
                reply_to_message_id=reply_to_message_id,
                before_commit=upload,
            )
        except Exception:
            db.rollback()
            self._discard_objects(uploaded_keys)
            raise
        if not created:
            self._discard_objects(uploaded_keys)  # tin trùng do request song song
        return result, created

    def _discard_objects(self, object_keys: list[str]) -> None:
        for object_key in object_keys:
            try:
                self.storage.delete_file(object_key)
            except Exception:
                logger.exception("Không thể dọn file đính kèm chưa được lưu vào DB.")

    def _prepare_send(
        self,
        db: Session,
        user: User,
        conversation_id: int,
        client_message_id: str | None,
        reply_to_message_id: int | None,
    ):
        """Mọi kiểm tra trước khi gửi; trả (conversation, me, tin_đã_tồn_tại | None)."""
        conversation, me = self._require_participant(db, user.id, conversation_id)
        if client_message_id:
            existing = self.repository.find_by_client_id(db, user.id, client_message_id)
            if existing is not None:
                if existing.conversation_id != conversation_id:
                    raise ChatError("client_message_id đã được dùng cho tin nhắn khác.", 409, "CLIENT_ID_CONFLICT")
                return conversation, me, self.message_data(existing)

        # Sau bước chống trùng: gửi lại tin cũ khi reconnect không bị tính vào giới hạn.
        self._throttle(self.limits.send_message, user.id)
        peer = self._peer_participant(db, conversation_id, user.id).user
        self._check_send(db, user, conversation, peer)

        if reply_to_message_id is not None:
            reply_to = self.repository.get_message(db, reply_to_message_id)
            if reply_to is None or reply_to.conversation_id != conversation_id:
                raise ChatError("Tin nhắn được trả lời không thuộc cuộc trò chuyện này.", 400, "INVALID_REPLY")
        return conversation, me, None

    def _persist_message(
        self,
        db: Session,
        user: User,
        conversation: Conversation,
        me: ConversationParticipant,
        *,
        message_type: str,
        content: str | None,
        client_message_id: str | None,
        reply_to_message_id: int | None,
        before_commit: Callable[[Message], None] | None = None,
    ) -> tuple[dict, bool]:
        # Lớp phòng thủ thứ hai (schema đã làm sạch): PostgreSQL từ chối NUL.
        content = strip_control_chars(content).strip() if content else None
        content = content or None
        if message_type == MESSAGE_TEXT and content is None:
            raise ChatError("Tin nhắn không được để trống.", 400, "EMPTY_MESSAGE")
        now = utcnow()
        message = Message(
            conversation_id=conversation.id,
            sender_id=user.id,
            message_type=message_type,
            content=content,
            reply_to_message_id=reply_to_message_id,
            client_message_id=client_message_id,
            created_at=now,
            updated_at=now,
        )
        db.add(message)
        try:
            db.flush()
            if before_commit is not None:
                before_commit(message)
            conversation.last_message_id = message.id
            conversation.last_message_at = now
            conversation.updated_at = now
            # Tin của chính mình luôn được xem là đã đọc.
            me.last_read_message_id = message.id
            me.last_read_at = now
            db.commit()
        except IntegrityError:
            db.rollback()
            if client_message_id:
                existing = self.repository.find_by_client_id(db, user.id, client_message_id)
                if existing is not None:
                    return self.message_data(existing), False
            raise
        db.refresh(message)
        return self.message_data(message), True

    def get_attachment_url(self, db: Session, user: User, attachment_id: int, download: bool = False) -> dict:
        """URL tải ngắn hạn — chỉ cho thành viên hội thoại, tin chưa thu hồi và chưa bị chính họ xóa."""
        not_found = ChatError("Không tìm thấy file đính kèm.", 404, "ATTACHMENT_NOT_FOUND")
        attachment = self.repository.get_attachment(db, attachment_id)
        if attachment is None:
            raise not_found
        message = attachment.message
        try:
            self._require_participant(db, user.id, message.conversation_id)
        except ChatError:
            raise not_found from None
        if message.is_recalled or self.repository.is_hidden(db, message.id, user.id):
            raise not_found
        try:
            url = self.storage.get_file_url(attachment.object_key, attachment.file_name, download)
        except MediaNotFoundError:
            raise not_found from None
        except MediaStorageError as error:
            raise ChatError("Không thể tạo liên kết tải file lúc này.", 502, "STORAGE_UNAVAILABLE") from error
        return {
            "attachment_id": attachment.id,
            "url": url,
            "expires_in": settings.media_url_expiry_seconds,
            "file_name": attachment.file_name,
            "mime_type": attachment.mime_type,
        }

    def mark_read(self, db: Session, user: User, conversation_id: int, last_message_id: int | None = None) -> dict:
        conversation, me = self._require_participant(db, user.id, conversation_id)
        latest = conversation.last_message_id or 0
        target = min(last_message_id, latest) if last_message_id else latest
        changed = target > (me.last_read_message_id or 0)
        if changed:
            me.last_read_message_id = target
            me.last_read_at = utcnow()
            # Đã đọc thì chắc chắn đã nhận.
            if target > (me.last_delivered_message_id or 0):
                me.last_delivered_message_id = target
            db.commit()
        return {
            "conversation_id": conversation_id,
            "user_id": user.id,
            "last_read_message_id": me.last_read_message_id,
            "last_read_at": iso(me.last_read_at),
            "changed": changed,
        }

    # ── Đã nhận (delivery receipt) ───────────────────────────────────────────
    @staticmethod
    def _delivered_data(participant: ConversationParticipant) -> dict:
        return {
            "conversation_id": participant.conversation_id,
            "user_id": participant.user_id,
            "last_delivered_message_id": participant.last_delivered_message_id,
        }

    def mark_delivered(self, db: Session, user_id: int, conversation_id: int, message_id: int) -> dict | None:
        """Ghi nhận tin đã tới thiết bị của user (watermark chỉ tăng). Trả None nếu không đổi."""
        participant = self.repository.get_participant(db, conversation_id, user_id)
        if participant is None or not participant.is_active:
            return None
        if message_id <= (participant.last_delivered_message_id or 0):
            return None
        participant.last_delivered_message_id = message_id
        db.commit()
        return self._delivered_data(participant)

    def mark_all_delivered(self, db: Session, user_id: int) -> list[dict]:
        """Khi user kết nối lại: mọi tin người khác gửi trong lúc offline được xem là đã nhận.
        Trả danh sách thay đổi kèm participant_ids để báo cho người gửi."""
        changes = []
        for participant, conversation in self.repository.undelivered_participations(db, user_id):
            participant.last_delivered_message_id = conversation.last_message_id
            changes.append(participant)
        if not changes:
            return []
        db.commit()
        return [
            {**self._delivered_data(item), "participant_ids": self.participant_ids(db, item.conversation_id)}
            for item in changes
        ]

    def recall_message(self, db: Session, user: User, message_id: int) -> tuple[dict, list[str]]:
        """Thu hồi tin nhắn (mọi người thấy "đã thu hồi"). Trả về object_key cần xóa khỏi MinIO."""
        message = self.repository.get_message(db, message_id)
        if message is None:
            raise ChatError("Không tìm thấy tin nhắn.", 404, "MESSAGE_NOT_FOUND")
        self._require_participant(db, user.id, message.conversation_id)
        now = utcnow()
        policy.ensure_can_recall(
            sender_id=message.sender_id,
            user_id=user.id,
            created_at=message.created_at,
            is_recalled=bool(message.is_recalled),
            now=now,
        )
        object_keys = [item.object_key for item in message.attachments]
        message.is_recalled = True
        message.recalled_at = now
        message.updated_at = now
        message.content = None
        message.attachments.clear()
        db.commit()
        db.refresh(message)
        return self.message_data(message), object_keys

    def hide_message(self, db: Session, user: User, message_id: int) -> dict:
        """Xóa tin nhắn ở phía người dùng hiện tại (người khác vẫn thấy)."""
        message = self.repository.get_message(db, message_id)
        if message is None:
            raise ChatError("Không tìm thấy tin nhắn.", 404, "MESSAGE_NOT_FOUND")
        self._require_participant(db, user.id, message.conversation_id)
        if not self.repository.is_hidden(db, message_id, user.id):
            db.add(MessageHidden(message_id=message_id, user_id=user.id, created_at=utcnow()))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()  # Đã bị ẩn bởi một request song song.
        return {"message_id": message_id, "conversation_id": message.conversation_id}

    def search_messages(self, db: Session, user: User, conversation_id: int, term: str, limit: int) -> list[dict]:
        self._require_participant(db, user.id, conversation_id)
        self._throttle(self.limits.search, user.id)
        if len(strip_control_chars(term).strip()) < 2:
            return []
        rows = self.repository.search_messages(db, conversation_id, user.id, term, limit)
        return [self.message_data(row) for row in rows]

    def unread_total(self, db: Session, user: User) -> int:
        return self.repository.unread_total(db, user.id)

    def ensure_participant(self, db: Session, user_id: int, conversation_id: int) -> None:
        self._require_participant(db, user_id, conversation_id)

    def participant_ids(self, db: Session, conversation_id: int) -> list[int]:
        return self.repository.participant_user_ids(db, conversation_id)

    def peer_ids(self, db: Session, user_id: int) -> list[int]:
        """Người có hội thoại chung với user — chỉ họ được biết trạng thái online của user."""
        return self.repository.peer_user_ids(db, user_id)

    def conversation_views(self, db: Session, conversation_id: int) -> dict[int, dict]:
        """Dữ liệu hội thoại theo góc nhìn từng thành viên (peer/permission khác nhau)."""
        views = {}
        for participant in self.repository.get_participants(db, conversation_id):
            if participant.is_active and participant.user is not None:
                views[participant.user_id] = self.get_conversation(db, participant.user, conversation_id)
        return views


chat_service = ChatService()
