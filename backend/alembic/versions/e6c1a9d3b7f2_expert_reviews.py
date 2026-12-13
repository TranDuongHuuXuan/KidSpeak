"""expert reviews

Revision ID: e6c1a9d3b7f2
Revises: d4b8e2f6a1c3
Create Date: 2026-12-13 14:00:00.000000

Dùng lại bảng reviews cho "học viên đánh giá giảng viên":
  - thêm expert_id; lesson_id được để trống (mỗi dòng đánh giá đúng một đối tượng);
  - mỗi học viên một đánh giá cho một giảng viên (unique user_id + expert_id);
  - admin ẩn đánh giá không phù hợp (is_hidden, hidden_reason); updated_at khi học viên sửa.
"""
from alembic import op
import sqlalchemy as sa

revision = "e6c1a9d3b7f2"
down_revision = "d4b8e2f6a1c3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("reviews") as batch:
        batch.add_column(sa.Column("expert_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("hidden_reason", sa.Text(), nullable=True))
        batch.add_column(sa.Column("updated_at", sa.DateTime(), nullable=True))
        batch.alter_column("lesson_id", existing_type=sa.Integer(), nullable=True)
        batch.create_foreign_key("fk_reviews_expert_id_users", "users", ["expert_id"], ["id"], ondelete="CASCADE")
        batch.create_unique_constraint("uq_reviews_user_expert", ["user_id", "expert_id"])
        batch.create_check_constraint(
            "ck_reviews_single_target",
            "(lesson_id IS NOT NULL AND expert_id IS NULL) OR (lesson_id IS NULL AND expert_id IS NOT NULL)",
        )
    op.create_index("ix_reviews_expert_id", "reviews", ["expert_id"])


def downgrade() -> None:
    op.drop_index("ix_reviews_expert_id", table_name="reviews")
    op.execute("DELETE FROM reviews WHERE expert_id IS NOT NULL")
    with op.batch_alter_table("reviews") as batch:
        batch.drop_constraint("ck_reviews_single_target", type_="check")
        batch.drop_constraint("uq_reviews_user_expert", type_="unique")
        batch.drop_constraint("fk_reviews_expert_id_users", type_="foreignkey")
        batch.alter_column("lesson_id", existing_type=sa.Integer(), nullable=False)
        batch.drop_column("updated_at")
        batch.drop_column("hidden_reason")
        batch.drop_column("is_hidden")
        batch.drop_column("expert_id")
