"""password change with email OTP

Revision ID: c7e2a9f4d1b8
Revises: b6f1c9d3e7a2
Create Date: 2026-12-09 10:00:00.000000

- Bảng password_reset_codes: mã OTP (đã băm) xác nhận đổi mật khẩu, hạn dùng, số lần nhập sai.
- users.password_changed_at: token phát hành trước mốc này bị từ chối (đăng xuất các phiên khác).
"""
from alembic import op
import sqlalchemy as sa

revision = "c7e2a9f4d1b8"
down_revision = "b6f1c9d3e7a2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_changed_at", sa.DateTime(), nullable=True))
    op.create_table(
        "password_reset_codes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("new_password_hash", sa.String(255), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("invalidated_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_password_reset_codes_user_id", "password_reset_codes", ["user_id"])
    op.create_index("ix_password_reset_codes_created_at", "password_reset_codes", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_password_reset_codes_created_at", table_name="password_reset_codes")
    op.drop_index("ix_password_reset_codes_user_id", table_name="password_reset_codes")
    op.drop_table("password_reset_codes")
    op.drop_column("users", "password_changed_at")
