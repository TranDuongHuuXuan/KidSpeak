"""recreate learning_resources and create resource_usages

Revision ID: 381ba9dee715
Revises: f2a3b4c5d6e7
Create Date: 2026-12-02 16:00:00.000000

Thay cấu trúc bảng learning_resources (bản f2a3b4c5d6e7) bằng cấu trúc mới:
- learning_resources: metadata học liệu do Expert tải lên (file thật ở MinIO, chỉ lưu object_key).
- resource_usages: gắn học liệu vào LESSON hoặc VOCABULARY (target_id đa hình, không có FK).

LƯU Ý: upgrade() DROP bảng learning_resources cũ → mất dữ liệu trong bảng đó (nếu có).
downgrade() tạo lại bảng cũ đúng cấu trúc của f2a3b4c5d6e7 (bảng rỗng).
"""
from alembic import op
import sqlalchemy as sa

revision = "381ba9dee715"
down_revision = "f2a3b4c5d6e7"
branch_labels = None
depends_on = None

UTC_NOW = sa.text("timezone('utc', now())")

# Cấu trúc cũ (f2a3b4c5d6e7) — chỉ dùng cho downgrade()
OLD_TYPES = "'document', 'spreadsheet', 'image', 'video', 'audio', 'archive'"
OLD_STATUSES = "'not_required', 'unassigned', 'draft', 'pending', 'approved', 'rejected'"


def _drop_old_learning_resources() -> None:
    op.drop_index("ix_learning_resources_type_status", table_name="learning_resources")
    op.drop_index("ix_learning_resources_target_vocabulary_id", table_name="learning_resources")
    op.drop_index("ix_learning_resources_target_category_id", table_name="learning_resources")
    op.drop_index("ix_learning_resources_created_by", table_name="learning_resources")
    op.drop_index("ix_learning_resources_id", table_name="learning_resources")
    op.drop_table("learning_resources")


def _create_old_learning_resources() -> None:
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
        sa.CheckConstraint(f"resource_type IN ({OLD_TYPES})", name="ck_learning_resources_type"),
        sa.CheckConstraint(f"approval_status IN ({OLD_STATUSES})", name="ck_learning_resources_status"),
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


def upgrade() -> None:
    _drop_old_learning_resources()

    op.create_table(
        "learning_resources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("expert_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("resource_type", sa.String(20), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=UTC_NOW),
        sa.Column("reject_status", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["expert_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_key"),
    )
    op.create_index("ix_learning_resources_id", "learning_resources", ["id"])
    op.create_index("ix_learning_resources_expert_id", "learning_resources", ["expert_id"])
    op.create_index("ix_learning_resources_resource_type", "learning_resources", ["resource_type"])

    op.create_table(
        "resource_usages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("resource_id", sa.Integer(), nullable=False),
        sa.Column("target_type", sa.String(20), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=UTC_NOW),
        sa.CheckConstraint(
            "target_type IN ('LESSON', 'VOCABULARY')",
            name="ck_resource_usages_target_type",
        ),
        sa.ForeignKeyConstraint(["resource_id"], ["learning_resources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "resource_id", "target_type", "target_id",
            name="uq_resource_usages_resource_target",
        ),
    )
    op.create_index("ix_resource_usages_id", "resource_usages", ["id"])
    op.create_index("ix_resource_usages_target", "resource_usages", ["target_type", "target_id"])


def downgrade() -> None:
    # resource_usages trước (phụ thuộc FK vào learning_resources)
    op.drop_index("ix_resource_usages_target", table_name="resource_usages")
    op.drop_index("ix_resource_usages_id", table_name="resource_usages")
    op.drop_table("resource_usages")  # kéo theo FK, unique và check constraint của bảng

    op.drop_index("ix_learning_resources_resource_type", table_name="learning_resources")
    op.drop_index("ix_learning_resources_expert_id", table_name="learning_resources")
    op.drop_index("ix_learning_resources_id", table_name="learning_resources")
    op.drop_table("learning_resources")

    _create_old_learning_resources()
