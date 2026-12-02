"""create learning_resources (Kho học liệu)

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-12-02 14:00:00.000000

Bảng học liệu (tài liệu, bảng tính, ảnh, video, âm thanh, tệp nén). File thật ở MinIO.
Ảnh/âm thanh/video có luồng duyệt: unassigned -> pending -> approved | rejected (draft sau khi cập nhật).
"""
from alembic import op
import sqlalchemy as sa

revision = "f2a3b4c5d6e7"
down_revision = "e1f2a3b4c5d6"
branch_labels = None
depends_on = None

TYPES = "'document', 'spreadsheet', 'image', 'video', 'audio', 'archive'"
STATUSES = "'not_required', 'unassigned', 'draft', 'pending', 'approved', 'rejected'"


def upgrade() -> None:
    op.create_table(
        "learning_resources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("resource_type", sa.String(20), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("thumbnail_key", sa.String(500), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("approval_status", sa.String(20), nullable=False, server_default="not_required"),
        sa.Column("target_type", sa.String(20), nullable=True),
        sa.Column("target_category_id", sa.Integer(), nullable=True),
        sa.Column("target_vocabulary_id", sa.Integer(), nullable=True),
        sa.Column("submitted_by", sa.Integer(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.CheckConstraint(f"resource_type IN ({TYPES})", name="ck_learning_resources_type"),
        sa.CheckConstraint(f"approval_status IN ({STATUSES})", name="ck_learning_resources_status"),
        sa.CheckConstraint(
            "target_type IS NULL OR target_type IN ('category', 'vocabulary')",
            name="ck_learning_resources_target_type",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_category_id"], ["lesson_categories.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_vocabulary_id"], ["vocabularies.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_key"),
    )
    op.create_index("ix_learning_resources_id", "learning_resources", ["id"])
    op.create_index("ix_learning_resources_created_by", "learning_resources", ["created_by"])
    op.create_index("ix_learning_resources_target_category_id", "learning_resources", ["target_category_id"])
    op.create_index("ix_learning_resources_target_vocabulary_id", "learning_resources", ["target_vocabulary_id"])
    op.create_index("ix_learning_resources_type_status", "learning_resources", ["resource_type", "approval_status"])


def downgrade() -> None:
    op.drop_index("ix_learning_resources_type_status", table_name="learning_resources")
    op.drop_index("ix_learning_resources_target_vocabulary_id", table_name="learning_resources")
    op.drop_index("ix_learning_resources_target_category_id", table_name="learning_resources")
    op.drop_index("ix_learning_resources_created_by", table_name="learning_resources")
    op.drop_index("ix_learning_resources_id", table_name="learning_resources")
    op.drop_table("learning_resources")
