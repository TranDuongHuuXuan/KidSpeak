"""forgot password

Revision ID: b8d4f1a6c2e9
Revises: a7c3e9d2b5f1
Create Date: 2026-12-09 22:00:00.000000

Dùng lại bảng password_reset_codes cho chức năng quên mật khẩu:
- purpose: "change" (đổi mật khẩu, mặc định cho dữ liệu cũ) | "reset" (quên mật khẩu).
- new_password_hash cho phép NULL (quên mật khẩu chỉ nhập mật khẩu mới sau khi xác nhận mã).
- verified_at, reset_token_hash: phiếu đặt lại mật khẩu dùng một lần sau khi mã đúng.
"""
from alembic import op
import sqlalchemy as sa

revision = "b8d4f1a6c2e9"
down_revision = "a7c3e9d2b5f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "password_reset_codes",
        sa.Column("purpose", sa.String(16), nullable=False, server_default="change"),
    )
    op.add_column("password_reset_codes", sa.Column("verified_at", sa.DateTime(), nullable=True))
    op.add_column("password_reset_codes", sa.Column("reset_token_hash", sa.String(64), nullable=True))
    op.create_index(
        "ix_password_reset_codes_reset_token_hash", "password_reset_codes", ["reset_token_hash"], unique=True,
    )
    op.alter_column("password_reset_codes", "new_password_hash", existing_type=sa.String(255), nullable=True)


def downgrade() -> None:
    # Mã quên mật khẩu chỉ sống vài phút: xóa đi để cột new_password_hash quay lại NOT NULL được.
    op.execute("DELETE FROM password_reset_codes WHERE purpose = 'reset' OR new_password_hash IS NULL")
    op.alter_column("password_reset_codes", "new_password_hash", existing_type=sa.String(255), nullable=False)
    op.drop_index("ix_password_reset_codes_reset_token_hash", table_name="password_reset_codes")
    op.drop_column("password_reset_codes", "reset_token_hash")
    op.drop_column("password_reset_codes", "verified_at")
    op.drop_column("password_reset_codes", "purpose")
