"""admin announcements

Revision ID: e4a9c7b2f1d3
Revises: d3f8b1a6c2e9
Create Date: 2026-12-09 14:00:00.000000

- Bảng announcements: bản tin Admin soạn (bản nháp / đã gửi).
- notifications.announcement_id: thông báo cá nhân sinh ra khi gửi bản tin (thu hồi = xóa theo cột này).
"""
from alembic import op
import sqlalchemy as sa

revision = "e4a9c7b2f1d3"
down_revision = "d3f8b1a6c2e9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("audience", sa.String(20), nullable=False, server_default="ALL"),
        sa.Column("type", sa.String(20), nullable=False, server_default="system"),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("recipient_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_announcements_id", "announcements", ["id"])
    op.create_index("ix_announcements_status", "announcements", ["status"])

    op.add_column("notifications", sa.Column("announcement_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_notifications_announcement_id", "notifications", "announcements",
        ["announcement_id"], ["id"], ondelete="CASCADE",
    )
    op.create_index("ix_notifications_announcement_id", "notifications", ["announcement_id"])


def downgrade() -> None:
    op.drop_index("ix_notifications_announcement_id", table_name="notifications")
    op.drop_constraint("fk_notifications_announcement_id", "notifications", type_="foreignkey")
    op.drop_column("notifications", "announcement_id")
    op.drop_index("ix_announcements_status", table_name="announcements")
    op.drop_index("ix_announcements_id", table_name="announcements")
    op.drop_table("announcements")
