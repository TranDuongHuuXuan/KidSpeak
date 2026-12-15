"""drop unused permissions and role_permissions tables

Phân quyền dùng cột role cố định (ADMIN / EXPERT / STUDENT) qua require_roles;
hai bảng permissions và role_permissions không còn code nào đọc hay ghi.

Revision ID: f3a7c2d9e5b1
Revises: e6c1a9d3b7f2
Create Date: 2026-12-15
"""
from alembic import op
import sqlalchemy as sa


revision = "f3a7c2d9e5b1"
down_revision = "e6c1a9d3b7f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # role_permissions có khoá ngoại tới permissions → xoá trước.
    op.drop_table("role_permissions")
    op.drop_table("permissions")


def downgrade() -> None:
    op.create_table(
        "permissions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index(op.f("ix_permissions_id"), "permissions", ["id"], unique=False)
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["permission_id"], ["permissions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("role_id", "permission_id"),
    )
