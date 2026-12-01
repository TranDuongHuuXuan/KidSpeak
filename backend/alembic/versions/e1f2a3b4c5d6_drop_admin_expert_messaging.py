"""drop legacy admin-expert messaging tables

Revision ID: e1f2a3b4c5d6
Revises: d7e8f9a0b1c2
Create Date: 2026-12-01 18:00:00.000000

Hệ thống chat mới (conversations/messages) đã thay thế hoàn toàn
admin_expert_conversations/admin_expert_messages. Trước khi xóa, đồng bộ bù
những hội thoại/tin nhắn được tạo qua API cũ SAU lần chuyển dữ liệu ở
d7e8f9a0b1c2 (đối chiếu theo người gửi + nội dung + thời điểm gửi), để không
mất dữ liệu ở môi trường đã dùng API cũ giữa hai lần migrate.
Downgrade dựng lại hai bảng cũ từ các hội thoại ADMIN_EXPERT của hệ thống mới.
"""
from alembic import op
import sqlalchemy as sa

revision = "e1f2a3b4c5d6"
down_revision = "d7e8f9a0b1c2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _sync_late_legacy_messages()

    op.drop_index("ix_admin_expert_messages_recipient_read", table_name="admin_expert_messages")
    op.drop_index("ix_admin_expert_messages_conversation_id_id", table_name="admin_expert_messages")
    op.drop_index("ix_admin_expert_messages_sent_at", table_name="admin_expert_messages")
    op.drop_index("ix_admin_expert_messages_recipient_id", table_name="admin_expert_messages")
    op.drop_index("ix_admin_expert_messages_sender_id", table_name="admin_expert_messages")
    op.drop_index("ix_admin_expert_messages_conversation_id", table_name="admin_expert_messages")
    op.drop_index("ix_admin_expert_messages_id", table_name="admin_expert_messages")
    op.drop_table("admin_expert_messages")
    op.drop_index("ix_admin_expert_conversations_updated_at", table_name="admin_expert_conversations")
    op.drop_index("ix_admin_expert_conversations_expert_id", table_name="admin_expert_conversations")
    op.drop_index("ix_admin_expert_conversations_admin_id", table_name="admin_expert_conversations")
    op.drop_index("ix_admin_expert_conversations_id", table_name="admin_expert_conversations")
    op.drop_table("admin_expert_conversations")


def _sync_late_legacy_messages() -> None:
    bind = op.get_bind()
    legacy = bind.execute(sa.text(
        "SELECT id, admin_id, expert_id, created_at, updated_at FROM admin_expert_conversations ORDER BY id"
    )).mappings().all()
    copied = 0
    for old in legacy:
        low, high = sorted((old["admin_id"], old["expert_id"]))
        key = f"{low}:{high}"
        conversation_id = bind.execute(
            sa.text("SELECT id FROM conversations WHERE direct_key = :key"), {"key": key}
        ).scalar()
        if conversation_id is None:
            conversation_id = bind.execute(sa.text(
                "INSERT INTO conversations "
                "(conversation_type, direct_key, created_by, is_active, created_at, updated_at) "
                "VALUES ('ADMIN_EXPERT', :key, :admin, TRUE, :created_at, :updated_at) RETURNING id"
            ), {"key": key, "admin": old["admin_id"], "created_at": old["created_at"], "updated_at": old["updated_at"]}).scalar_one()
        for user_id in (old["admin_id"], old["expert_id"]):
            bind.execute(sa.text(
                "INSERT INTO conversation_participants (conversation_id, user_id, joined_at, is_muted, is_active) "
                "SELECT :cid, :uid, :joined, FALSE, TRUE WHERE NOT EXISTS ("
                "  SELECT 1 FROM conversation_participants WHERE conversation_id = :cid AND user_id = :uid)"
            ), {"cid": conversation_id, "uid": user_id, "joined": old["created_at"]})

        result = bind.execute(sa.text(
            "INSERT INTO messages (conversation_id, sender_id, message_type, content, created_at, updated_at, is_recalled) "
            "SELECT :cid, m.sender_id, 'text', m.content, m.sent_at, m.sent_at, FALSE "
            "FROM admin_expert_messages m "
            "WHERE m.conversation_id = :old_id AND NOT EXISTS ("
            "  SELECT 1 FROM messages n WHERE n.conversation_id = :cid AND n.sender_id = m.sender_id "
            "  AND n.content = m.content AND n.created_at = m.sent_at) "
            "ORDER BY m.id"
        ), {"cid": conversation_id, "old_id": old["id"]})
        copied += result.rowcount or 0

        bind.execute(sa.text(
            "UPDATE conversations c SET last_message_id = latest.id, last_message_at = latest.created_at "
            "FROM (SELECT id, created_at FROM messages WHERE conversation_id = :cid "
            "      ORDER BY created_at DESC, id DESC LIMIT 1) AS latest "
            "WHERE c.id = :cid AND (c.last_message_at IS NULL OR latest.created_at > c.last_message_at)"
        ), {"cid": conversation_id})
    if copied:
        print(f"[e1f2a3b4c5d6] Đã đồng bộ bù {copied} tin nhắn từ hệ thống nhắn tin cũ.")


def downgrade() -> None:
    op.create_table(
        "admin_expert_conversations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("admin_id", sa.Integer(), nullable=False),
        sa.Column("expert_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["admin_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["expert_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("admin_id", "expert_id", name="uq_admin_expert_conversation_pair"),
    )
    op.create_index("ix_admin_expert_conversations_id", "admin_expert_conversations", ["id"])
    op.create_index("ix_admin_expert_conversations_admin_id", "admin_expert_conversations", ["admin_id"])
    op.create_index("ix_admin_expert_conversations_expert_id", "admin_expert_conversations", ["expert_id"])
    op.create_index("ix_admin_expert_conversations_updated_at", "admin_expert_conversations", ["updated_at"])

    op.create_table(
        "admin_expert_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("sender_id", sa.Integer(), nullable=False),
        sa.Column("recipient_id", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=False),
        sa.Column("read_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["conversation_id"], ["admin_expert_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recipient_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_expert_messages_id", "admin_expert_messages", ["id"])
    op.create_index("ix_admin_expert_messages_conversation_id", "admin_expert_messages", ["conversation_id"])
    op.create_index("ix_admin_expert_messages_sender_id", "admin_expert_messages", ["sender_id"])
    op.create_index("ix_admin_expert_messages_recipient_id", "admin_expert_messages", ["recipient_id"])
    op.create_index("ix_admin_expert_messages_sent_at", "admin_expert_messages", ["sent_at"])
    op.create_index("ix_admin_expert_messages_conversation_id_id", "admin_expert_messages", ["conversation_id", "id"])
    op.create_index("ix_admin_expert_messages_recipient_read", "admin_expert_messages", ["recipient_id", "read_at"])

    # Dựng lại dữ liệu cũ từ hội thoại ADMIN_EXPERT (chỉ tin văn bản chưa thu hồi; hệ thống cũ không có file).
    bind = op.get_bind()
    pairs = bind.execute(sa.text(
        "SELECT c.id, c.created_at, c.updated_at, admin.user_id AS admin_id, expert.user_id AS expert_id "
        "FROM conversations c "
        "JOIN conversation_participants admin ON admin.conversation_id = c.id "
        "JOIN users au ON au.id = admin.user_id "
        "JOIN roles ar ON ar.id = au.role_id AND UPPER(ar.name) = 'ADMIN' "
        "JOIN conversation_participants expert ON expert.conversation_id = c.id AND expert.user_id <> admin.user_id "
        "WHERE c.conversation_type = 'ADMIN_EXPERT'"
    )).mappings().all()
    for pair in pairs:
        old_id = bind.execute(sa.text(
            "INSERT INTO admin_expert_conversations (admin_id, expert_id, created_at, updated_at) "
            "VALUES (:a, :e, :c, :u) RETURNING id"
        ), {"a": pair["admin_id"], "e": pair["expert_id"], "c": pair["created_at"], "u": pair["updated_at"]}).scalar_one()
        bind.execute(sa.text(
            "INSERT INTO admin_expert_messages (conversation_id, sender_id, recipient_id, content, sent_at, read_at) "
            "SELECT :old_id, m.sender_id, "
            "  CASE WHEN m.sender_id = :a THEN :e ELSE :a END, m.content, m.created_at, "
            "  CASE WHEN p.last_read_message_id >= m.id THEN COALESCE(p.last_read_at, m.created_at) END "
            "FROM messages m "
            "JOIN conversation_participants p ON p.conversation_id = m.conversation_id "
            "  AND p.user_id = CASE WHEN m.sender_id = :a THEN :e ELSE :a END "
            "WHERE m.conversation_id = :cid AND m.message_type = 'text' AND m.is_recalled = FALSE "
            "  AND m.content IS NOT NULL ORDER BY m.id"
        ), {"old_id": old_id, "cid": pair["id"], "a": pair["admin_id"], "e": pair["expert_id"]})
