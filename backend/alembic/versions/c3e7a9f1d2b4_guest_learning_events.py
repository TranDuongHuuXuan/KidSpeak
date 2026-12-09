"""guest learning events

Revision ID: c3e7a9f1d2b4
Revises: b8d4f1a6c2e9
Create Date: 2026-12-10 10:00:00.000000

Bảng sự kiện học thử (lượt chấm của khách, lượt lưu kết quả học thử vào tài khoản) để thống kê.
Cấu hình học thử (chủ đề, số từ, lượt chấm / ngày) nằm trong system_settings, không cần bảng mới.
"""
from alembic import op
import sqlalchemy as sa

revision = "c3e7a9f1d2b4"
down_revision = "b8d4f1a6c2e9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guest_learning_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event", sa.String(16), nullable=False),
        sa.Column("guest_key", sa.String(80), nullable=False),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True),
        sa.Column("vocabulary_id", sa.Integer(), sa.ForeignKey("vocabularies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_guest_learning_events_guest_key", "guest_learning_events", ["guest_key"])
    op.create_index("ix_guest_learning_events_created_at", "guest_learning_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_guest_learning_events_created_at", table_name="guest_learning_events")
    op.drop_index("ix_guest_learning_events_guest_key", table_name="guest_learning_events")
    op.drop_table("guest_learning_events")
