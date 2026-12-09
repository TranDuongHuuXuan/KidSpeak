"""system settings

Revision ID: f5b2d8e1a7c4
Revises: e4a9c7b2f1d3
Create Date: 2026-12-09 18:00:00.000000

- Bảng system_settings (key → JSON): bảo trì toàn hệ thống + trạng thái từng chức năng
  (Hoạt động / Bảo trì / Tắt) của học sinh và giáo viên.
"""
from alembic import op
import sqlalchemy as sa

revision = "f5b2d8e1a7c4"
down_revision = "e4a9c7b2f1d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("system_settings")
