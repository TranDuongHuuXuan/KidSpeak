"""users: add specialty and bio for expert profile

Revision ID: b6f1c9d3e7a2
Revises: a4d8e2f6b1c3
Create Date: 2026-12-04 10:00:00.000000

Chuyên môn và giới thiệu của giảng viên — hiển thị cho học viên ở màn "Đăng ký giáo viên học tập".
Cột nullable, không ảnh hưởng dữ liệu hiện có.
"""
from alembic import op
import sqlalchemy as sa

revision = "b6f1c9d3e7a2"
down_revision = "a4d8e2f6b1c3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("specialty", sa.String(150), nullable=True))
    op.add_column("users", sa.Column("bio", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "bio")
    op.drop_column("users", "specialty")
