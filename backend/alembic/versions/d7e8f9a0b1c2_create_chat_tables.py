"""create realtime chat tables and migrate admin-expert messaging

Revision ID: d7e8f9a0b1c2
Revises: c3d4e5f6a7b8
Create Date: 2026-12-01 12:00:00.000000

Tạo hệ thống chat tổng quát (ADMIN_EXPERT / ADMIN_STUDENT / EXPERT_STUDENT)
và chuyển toàn bộ dữ liệu từ admin_expert_conversations/admin_expert_messages
sang bảng mới. Bảng cũ CHƯA bị xóa ở revision này (sẽ xóa ở giai đoạn dọn dẹp).
"""
from alembic import op
import sqlalchemy as sa

revision = "d7e8f9a0b1c2"
down_revision = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("conversation_type", sa.String(20), nullable=False),
        sa.Column("direct_key", sa.String(50), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("last_message_id", sa.Integer(), nullable=True),
        sa.Column("last_message_at", sa.DateTime(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "conversation_type IN ('ADMIN_EXPERT', 'ADMIN_STUDENT', 'EXPERT_STUDENT')",
            name="ck_conversations_type",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("direct_key"),
    )
    op.create_index("ix_conversations_id", "conversations", ["id"])
    op.create_index("ix_conversations_created_by", "conversations", ["created_by"])
    op.create_index("ix_conversations_last_message_at", "conversations", ["last_message_at"])

    op.create_table(
        "conversation_participants",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("joined_at", sa.DateTime(), nullable=False),
        sa.Column("last_read_message_id", sa.Integer(), nullable=True),
        sa.Column("last_read_at", sa.DateTime(), nullable=True),
        sa.Column("last_delivered_message_id", sa.Integer(), nullable=True),
        sa.Column("is_muted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conversation_id", "user_id", name="uq_conversation_participant"),
    )
    op.create_index("ix_conversation_participants_id", "conversation_participants", ["id"])
    op.create_index("ix_conversation_participants_conversation_id", "conversation_participants", ["conversation_id"])
    op.create_index("ix_conversation_participants_user_id", "conversation_participants", ["user_id"])
    op.create_index("ix_conversation_participants_user_active", "conversation_participants", ["user_id", "is_active"])

    op.create_table(
        "messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("sender_id", sa.Integer(), nullable=False),
        sa.Column("message_type", sa.String(10), nullable=False, server_default="text"),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("reply_to_message_id", sa.Integer(), nullable=True),
        sa.Column("client_message_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("is_recalled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("recalled_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "message_type IN ('text', 'image', 'audio', 'file')",
            name="ck_messages_type",
        ),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reply_to_message_id"], ["messages.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sender_id", "client_message_id", name="uq_messages_sender_client_id"),
    )
    op.create_index("ix_messages_id", "messages", ["id"])
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"])
    op.create_index("ix_messages_sender_id", "messages", ["sender_id"])
    op.create_index("ix_messages_created_at", "messages", ["created_at"])
    op.create_index("ix_messages_conversation_id_id", "messages", ["conversation_id", "id"])

    op.create_foreign_key(
        "fk_conversations_last_message_id",
        "conversations",
        "messages",
        ["last_message_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "message_attachments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("file_type", sa.String(10), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("duration", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "file_type IN ('image', 'audio', 'file')",
            name="ck_message_attachments_file_type",
        ),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_key"),
    )
    op.create_index("ix_message_attachments_id", "message_attachments", ["id"])
    op.create_index("ix_message_attachments_message_id", "message_attachments", ["message_id"])

    op.create_table(
        "message_hidden",
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("message_id", "user_id"),
    )
    op.create_index("ix_message_hidden_user_id", "message_hidden", ["user_id"])

    _migrate_admin_expert_data()


def _migrate_admin_expert_data() -> None:
    """Chuyển hội thoại Admin–Expert cũ sang bảng chat mới (giữ thứ tự tin nhắn)."""
    bind = op.get_bind()
    old_conversations = bind.execute(sa.text(
        "SELECT id, admin_id, expert_id, created_at, updated_at "
        "FROM admin_expert_conversations ORDER BY id"
    )).mappings().all()

    for old in old_conversations:
        old_messages = bind.execute(sa.text(
            "SELECT id, sender_id, recipient_id, content, sent_at, read_at "
            "FROM admin_expert_messages WHERE conversation_id = :cid ORDER BY id"
        ), {"cid": old["id"]}).mappings().all()

        low, high = sorted((old["admin_id"], old["expert_id"]))
        created_by = old_messages[0]["sender_id"] if old_messages else old["admin_id"]
        conversation_id = bind.execute(sa.text(
            "INSERT INTO conversations "
            "(conversation_type, direct_key, created_by, is_active, created_at, updated_at) "
            "VALUES ('ADMIN_EXPERT', :key, :created_by, TRUE, :created_at, :updated_at) "
            "RETURNING id"
        ), {
            "key": f"{low}:{high}",
            "created_by": created_by,
            "created_at": old["created_at"],
            "updated_at": old["updated_at"],
        }).scalar_one()

        last_message_id = None
        last_message_at = None
        read_watermark = {old["admin_id"]: None, old["expert_id"]: None}
        read_at = {old["admin_id"]: None, old["expert_id"]: None}
        for row in old_messages:
            new_id = bind.execute(sa.text(
                "INSERT INTO messages "
                "(conversation_id, sender_id, message_type, content, created_at, updated_at, is_recalled) "
                "VALUES (:cid, :sender, 'text', :content, :sent_at, :sent_at, FALSE) RETURNING id"
            ), {
                "cid": conversation_id,
                "sender": row["sender_id"],
                "content": row["content"],
                "sent_at": row["sent_at"],
            }).scalar_one()
            last_message_id, last_message_at = new_id, row["sent_at"]
            if row["read_at"] is not None and row["recipient_id"] in read_watermark:
                read_watermark[row["recipient_id"]] = new_id
                read_at[row["recipient_id"]] = row["read_at"]

        for user_id in (old["admin_id"], old["expert_id"]):
            bind.execute(sa.text(
                "INSERT INTO conversation_participants "
                "(conversation_id, user_id, joined_at, last_read_message_id, last_read_at, "
                "is_muted, is_active) "
                "VALUES (:cid, :uid, :joined_at, :read_id, :read_at, FALSE, TRUE)"
            ), {
                "cid": conversation_id,
                "uid": user_id,
                "joined_at": old["created_at"],
                "read_id": read_watermark[user_id],
                "read_at": read_at[user_id],
            })

        if last_message_id is not None:
            bind.execute(sa.text(
                "UPDATE conversations SET last_message_id = :mid, last_message_at = :at "
                "WHERE id = :cid"
            ), {"mid": last_message_id, "at": last_message_at, "cid": conversation_id})


def downgrade() -> None:
    # Dữ liệu gốc vẫn còn trong admin_expert_* nên chỉ cần xóa bảng mới.
    op.drop_index("ix_message_hidden_user_id", table_name="message_hidden")
    op.drop_table("message_hidden")
    op.drop_index("ix_message_attachments_message_id", table_name="message_attachments")
    op.drop_index("ix_message_attachments_id", table_name="message_attachments")
    op.drop_table("message_attachments")
    op.drop_constraint("fk_conversations_last_message_id", "conversations", type_="foreignkey")
    op.drop_index("ix_messages_conversation_id_id", table_name="messages")
    op.drop_index("ix_messages_created_at", table_name="messages")
    op.drop_index("ix_messages_sender_id", table_name="messages")
    op.drop_index("ix_messages_conversation_id", table_name="messages")
    op.drop_index("ix_messages_id", table_name="messages")
    op.drop_table("messages")
    op.drop_index("ix_conversation_participants_user_active", table_name="conversation_participants")
    op.drop_index("ix_conversation_participants_user_id", table_name="conversation_participants")
    op.drop_index("ix_conversation_participants_conversation_id", table_name="conversation_participants")
    op.drop_index("ix_conversation_participants_id", table_name="conversation_participants")
    op.drop_table("conversation_participants")
    op.drop_index("ix_conversations_last_message_at", table_name="conversations")
    op.drop_index("ix_conversations_created_by", table_name="conversations")
    op.drop_index("ix_conversations_id", table_name="conversations")
    op.drop_table("conversations")
