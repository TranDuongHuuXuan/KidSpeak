from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.orm import Session, aliased, joinedload, selectinload

from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.message import Message
from app.models.message_attachment import MessageAttachment
from app.models.message_hidden import MessageHidden
from app.models.student_teacher import StudentTeacher
from app.models.user import User
from app.utils.text import strip_control_chars


def like_pattern(term: str) -> str:
    """Pattern LIKE an toàn: bỏ ký tự điều khiển (NUL gây lỗi PostgreSQL), escape ký tự đặc biệt."""
    escaped = strip_control_chars(term).strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _not_hidden_for(user_id: int):
    return ~exists().where(
        MessageHidden.message_id == Message.id,
        MessageHidden.user_id == user_id,
    )


class ChatRepository:
    # ── Users ────────────────────────────────────────────────────────────────
    @staticmethod
    def get_user(db: Session, user_id: int) -> User | None:
        return db.query(User).options(joinedload(User.role)).filter(User.id == user_id).first()

    @staticmethod
    def has_teaching_link(db: Session, expert_id: int, student_id: int) -> bool:
        return db.query(
            exists().where(
                StudentTeacher.teacher_id == expert_id,
                StudentTeacher.student_id == student_id,
            )
        ).scalar()

    @staticmethod
    def list_contacts(
        db: Session,
        user_id: int,
        role_ids: list[int],
        student_role_id: int,
        restrict_students_to_teacher: bool,
        search: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[User], int]:
        query = db.query(User).options(joinedload(User.role)).filter(
            User.id != user_id,
            User.is_active.is_(True),
            User.role_id.in_(role_ids),
        )
        if restrict_students_to_teacher:
            linked_students = select(StudentTeacher.student_id).where(StudentTeacher.teacher_id == user_id)
            query = query.filter(or_(User.role_id != student_role_id, User.id.in_(linked_students)))
        if search and search.strip():
            pattern = like_pattern(search)
            query = query.filter(or_(
                User.full_name.ilike(pattern, escape="\\"),
                User.email.ilike(pattern, escape="\\"),
            ))
        total = query.order_by(None).count()
        rows = query.order_by(User.full_name.asc(), User.id.asc()).offset(offset).limit(limit).all()
        return rows, total

    # ── Conversations ────────────────────────────────────────────────────────
    @staticmethod
    def get_conversation(db: Session, conversation_id: int) -> Conversation | None:
        return db.query(Conversation).filter(Conversation.id == conversation_id).first()

    @staticmethod
    def get_by_direct_key(db: Session, direct_key: str) -> Conversation | None:
        return db.query(Conversation).filter(Conversation.direct_key == direct_key).first()

    @staticmethod
    def conversation_ids_by_keys(db: Session, keys: list[str]) -> dict[str, int]:
        if not keys:
            return {}
        rows = db.query(Conversation.direct_key, Conversation.id).filter(Conversation.direct_key.in_(keys)).all()
        return {key: conversation_id for key, conversation_id in rows}

    @staticmethod
    def get_participant(db: Session, conversation_id: int, user_id: int) -> ConversationParticipant | None:
        return db.query(ConversationParticipant).filter(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.user_id == user_id,
        ).first()

    @staticmethod
    def get_participants(db: Session, conversation_id: int) -> list[ConversationParticipant]:
        return db.query(ConversationParticipant).options(
            joinedload(ConversationParticipant.user).joinedload(User.role)
        ).filter(ConversationParticipant.conversation_id == conversation_id).all()

    @staticmethod
    def participant_user_ids(db: Session, conversation_id: int) -> list[int]:
        rows = db.query(ConversationParticipant.user_id).filter(
            ConversationParticipant.conversation_id == conversation_id,
            ConversationParticipant.is_active.is_(True),
        ).all()
        return [row[0] for row in rows]

    @staticmethod
    def peer_user_ids(db: Session, user_id: int) -> list[int]:
        """Những người đang có hội thoại chung với user (dùng cho presence)."""
        me = aliased(ConversationParticipant)
        other = aliased(ConversationParticipant)
        rows = db.query(other.user_id).join(
            me, and_(me.conversation_id == other.conversation_id, me.user_id == user_id, me.is_active.is_(True))
        ).filter(other.user_id != user_id, other.is_active.is_(True)).distinct().all()
        return [row[0] for row in rows]

    @staticmethod
    def list_conversations(
        db: Session,
        user_id: int,
        search: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[tuple[Conversation, ConversationParticipant, ConversationParticipant, User]], int]:
        me = aliased(ConversationParticipant)
        other = aliased(ConversationParticipant)
        peer = aliased(User)
        query = db.query(Conversation, me, other, peer).join(
            me,
            and_(me.conversation_id == Conversation.id, me.user_id == user_id, me.is_active.is_(True)),
        ).join(
            other,
            and_(other.conversation_id == Conversation.id, other.user_id != user_id),
        ).join(peer, peer.id == other.user_id).filter(
            # Ẩn hội thoại rỗng do người khác tạo (chưa có tin nhắn nào).
            or_(Conversation.last_message_id.isnot(None), Conversation.created_by == user_id)
        )
        if search and search.strip():
            query = query.filter(peer.full_name.ilike(like_pattern(search), escape="\\"))
        total = query.order_by(None).count()
        rows = query.options(
            joinedload(Conversation.last_message).selectinload(Message.attachments),
            joinedload(peer.role),
        ).order_by(
            func.coalesce(Conversation.last_message_at, Conversation.created_at).desc(),
            Conversation.id.desc(),
        ).offset(offset).limit(limit).all()
        return rows, total

    @staticmethod
    def undelivered_participations(db: Session, user_id: int) -> list[tuple[ConversationParticipant, Conversation]]:
        """Hội thoại có tin mới nhất do NGƯỜI KHÁC gửi mà user chưa nhận (đã đọc cũng tính là đã nhận)."""
        last = aliased(Message)
        delivered = func.coalesce(ConversationParticipant.last_delivered_message_id, 0)
        read = func.coalesce(ConversationParticipant.last_read_message_id, 0)
        received_up_to = case((delivered >= read, delivered), else_=read)  # GREATEST, chạy được cả SQLite
        return db.query(ConversationParticipant, Conversation).join(
            Conversation, Conversation.id == ConversationParticipant.conversation_id
        ).join(last, last.id == Conversation.last_message_id).filter(
            ConversationParticipant.user_id == user_id,
            ConversationParticipant.is_active.is_(True),
            last.sender_id != user_id,
            Conversation.last_message_id > received_up_to,
        ).all()

    @staticmethod
    def unread_counts(db: Session, user_id: int, conversation_ids: list[int]) -> dict[int, int]:
        if not conversation_ids:
            return {}
        participant = ConversationParticipant
        rows = db.query(Message.conversation_id, func.count(Message.id)).join(
            participant,
            and_(participant.conversation_id == Message.conversation_id, participant.user_id == user_id),
        ).filter(
            Message.conversation_id.in_(conversation_ids),
            Message.sender_id != user_id,
            Message.id > func.coalesce(participant.last_read_message_id, 0),
            _not_hidden_for(user_id),
        ).group_by(Message.conversation_id).all()
        return {conversation_id: count for conversation_id, count in rows}

    @staticmethod
    def unread_total(db: Session, user_id: int) -> int:
        participant = ConversationParticipant
        return db.query(func.count(Message.id)).join(
            participant,
            and_(
                participant.conversation_id == Message.conversation_id,
                participant.user_id == user_id,
                participant.is_active.is_(True),
            ),
        ).filter(
            Message.sender_id != user_id,
            Message.id > func.coalesce(participant.last_read_message_id, 0),
            _not_hidden_for(user_id),
        ).scalar() or 0

    # ── Messages ─────────────────────────────────────────────────────────────
    @staticmethod
    def get_message(db: Session, message_id: int) -> Message | None:
        return db.query(Message).options(selectinload(Message.attachments)).filter(Message.id == message_id).first()

    @staticmethod
    def find_by_client_id(db: Session, sender_id: int, client_message_id: str) -> Message | None:
        return db.query(Message).options(selectinload(Message.attachments)).filter(
            Message.sender_id == sender_id,
            Message.client_message_id == client_message_id,
        ).first()

    @staticmethod
    def get_messages(
        db: Session,
        conversation_id: int,
        user_id: int,
        before_id: int | None,
        after_id: int | None,
        limit: int,
    ) -> tuple[list[Message], bool]:
        query = db.query(Message).options(
            selectinload(Message.attachments),
            joinedload(Message.reply_to),
        ).filter(Message.conversation_id == conversation_id, _not_hidden_for(user_id))
        if after_id is not None:
            rows = query.filter(Message.id > after_id).order_by(Message.id.asc()).limit(limit + 1).all()
            return rows[:limit], len(rows) > limit
        if before_id is not None:
            query = query.filter(Message.id < before_id)
        rows_desc = query.order_by(Message.id.desc()).limit(limit + 1).all()
        return list(reversed(rows_desc[:limit])), len(rows_desc) > limit

    @staticmethod
    def search_messages(db: Session, conversation_id: int, user_id: int, term: str, limit: int) -> list[Message]:
        return db.query(Message).filter(
            Message.conversation_id == conversation_id,
            Message.is_recalled.is_(False),
            Message.content.ilike(like_pattern(term), escape="\\"),
            _not_hidden_for(user_id),
        ).order_by(Message.id.desc()).limit(limit).all()

    @staticmethod
    def get_attachment(db: Session, attachment_id: int) -> MessageAttachment | None:
        return db.query(MessageAttachment).options(joinedload(MessageAttachment.message)).filter(
            MessageAttachment.id == attachment_id
        ).first()

    @staticmethod
    def is_hidden(db: Session, message_id: int, user_id: int) -> bool:
        return db.query(
            exists().where(MessageHidden.message_id == message_id, MessageHidden.user_id == user_id)
        ).scalar()


chat_repository = ChatRepository()
