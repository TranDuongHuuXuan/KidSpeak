"""spelling clips

Revision ID: d4b8e2f6a1c3
Revises: c3e7a9f1d2b4
Create Date: 2026-12-13 10:00:00.000000

Kho âm đánh vần dùng chung: mỗi mảnh (tên âm đầu, vần, tên thanh, cả tiếng) một file audio,
mọi từ vựng chứa mảnh đó dùng lại → trang học phát đúng audio của server cho từng khối ghép tiếng.
"""
from alembic import op
import sqlalchemy as sa

revision = "d4b8e2f6a1c3"
down_revision = "c3e7a9f1d2b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "spelling_clips",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("text", sa.String(50), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("object_key", sa.String(500), nullable=True),
        sa.Column("source", sa.String(20), nullable=False, server_default="tts"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_spelling_clips_id", "spelling_clips", ["id"])
    op.create_index("ix_spelling_clips_text", "spelling_clips", ["text"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_spelling_clips_text", table_name="spelling_clips")
    op.drop_index("ix_spelling_clips_id", table_name="spelling_clips")
    op.drop_table("spelling_clips")
