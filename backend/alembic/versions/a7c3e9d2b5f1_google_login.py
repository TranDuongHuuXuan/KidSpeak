"""google login

Revision ID: a7c3e9d2b5f1
Revises: f5b2d8e1a7c4
Create Date: 2026-12-09 20:00:00.000000

- users.google_id: "sub" của tài khoản Google (duy nhất).
- users.password cho phép NULL: tài khoản tạo bằng Google không có mật khẩu.
"""
from alembic import op
import sqlalchemy as sa

revision = "a7c3e9d2b5f1"
down_revision = "f5b2d8e1a7c4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("google_id", sa.String(64), nullable=True))
    op.create_index("ix_users_google_id", "users", ["google_id"], unique=True)
    op.alter_column("users", "password", existing_type=sa.String(255), nullable=True)


def downgrade() -> None:
    # Không tự xóa dữ liệu: còn tài khoản không có mật khẩu (tạo bằng Google) thì dừng để xử lý thủ công.
    remaining = op.get_bind().execute(sa.text("SELECT COUNT(*) FROM users WHERE password IS NULL")).scalar()
    if remaining:
        raise RuntimeError(
            f"Còn {remaining} tài khoản đăng nhập bằng Google (password NULL); xử lý trước khi downgrade."
        )
    op.alter_column("users", "password", existing_type=sa.String(255), nullable=False)
    op.drop_index("ix_users_google_id", table_name="users")
    op.drop_column("users", "google_id")
