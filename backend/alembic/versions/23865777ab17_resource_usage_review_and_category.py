"""resource_usages: review workflow + attach to category

Revision ID: 23865777ab17
Revises: 381ba9dee715
Create Date: 2026-12-03 10:00:00.000000

- target_type cho phép thêm CATEGORY (chủ đề, bảng lesson_categories).
- Mỗi lần đính kèm là một yêu cầu duyệt: status PENDING | APPROVED | REJECTED,
  submitted_at, reject_reason, reviewed_by (FK users, SET NULL), reviewed_at.
Bản ghi cũ (nếu có) được coi là PENDING, submitted_at = created_at.
"""
from alembic import op
import sqlalchemy as sa

revision = "23865777ab17"
down_revision = "381ba9dee715"
branch_labels = None
depends_on = None

UTC_NOW = sa.text("timezone('utc', now())")


def upgrade() -> None:
    op.drop_constraint("ck_resource_usages_target_type", "resource_usages", type_="check")
    op.create_check_constraint(
        "ck_resource_usages_target_type",
        "resource_usages",
        "target_type IN ('CATEGORY', 'LESSON', 'VOCABULARY')",
    )

    op.add_column("resource_usages", sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"))
    op.add_column("resource_usages", sa.Column("submitted_at", sa.DateTime(), nullable=False, server_default=UTC_NOW))
    op.add_column("resource_usages", sa.Column("reject_reason", sa.Text(), nullable=True))
    op.add_column("resource_usages", sa.Column("reviewed_by", sa.Integer(), nullable=True))
    op.add_column("resource_usages", sa.Column("reviewed_at", sa.DateTime(), nullable=True))
    op.execute("UPDATE resource_usages SET submitted_at = created_at")

    op.create_check_constraint(
        "ck_resource_usages_status",
        "resource_usages",
        "status IN ('PENDING', 'APPROVED', 'REJECTED')",
    )
    op.create_foreign_key(
        "fk_resource_usages_reviewed_by_users",
        "resource_usages",
        "users",
        ["reviewed_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_resource_usages_status_submitted", "resource_usages", ["status", "submitted_at"])


def downgrade() -> None:
    op.drop_index("ix_resource_usages_status_submitted", table_name="resource_usages")
    op.drop_constraint("fk_resource_usages_reviewed_by_users", "resource_usages", type_="foreignkey")
    op.drop_constraint("ck_resource_usages_status", "resource_usages", type_="check")
    op.drop_column("resource_usages", "reviewed_at")
    op.drop_column("resource_usages", "reviewed_by")
    op.drop_column("resource_usages", "reject_reason")
    op.drop_column("resource_usages", "submitted_at")
    op.drop_column("resource_usages", "status")

    # Cấu trúc cũ không có CATEGORY → xóa các lần đính kèm vào chủ đề trước khi khôi phục check.
    op.execute("DELETE FROM resource_usages WHERE target_type = 'CATEGORY'")
    op.drop_constraint("ck_resource_usages_target_type", "resource_usages", type_="check")
    op.create_check_constraint(
        "ck_resource_usages_target_type",
        "resource_usages",
        "target_type IN ('LESSON', 'VOCABULARY')",
    )
