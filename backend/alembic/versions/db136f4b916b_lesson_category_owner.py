"""lesson_categories: owner (expert_id) + per-owner unique name

Revision ID: db136f4b916b
Revises: 23865777ab17
Create Date: 2026-12-03 15:00:00.000000

- Thêm lesson_categories.expert_id (FK users.id, ON DELETE RESTRICT, nullable, có index).
  NULL = danh mục dùng chung (Admin tạo). Khác NULL = danh mục riêng của Expert.
- Dữ liệu cũ: KHÔNG tự gán chủ sở hữu — mọi danh mục hiện có giữ expert_id = NULL
  (dùng chung, đúng như hành vi trước đây: mọi Expert đều thấy). Gán chủ sở hữu thủ công
  nếu cần (xem câu SQL gợi ý trong báo cáo / README).
- Tên danh mục: bỏ unique toàn hệ thống (lesson_categories_name_key), thay bằng unique
  không phân biệt hoa thường trong phạm vi chủ sở hữu (2 partial unique index), để
  Expert A và Expert B có thể cùng có danh mục "Động vật".

Bảng lessons KHÔNG thêm cột: lessons.creator_id (đã có FK users + index) là chủ sở hữu.
Bảng vocabularies KHÔNG thêm cột: chủ sở hữu xác định qua bài học cha (lesson_id).
"""
from alembic import op
import sqlalchemy as sa

revision = "db136f4b916b"
down_revision = "23865777ab17"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lesson_categories", sa.Column("expert_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_lesson_categories_expert_id_users",
        "lesson_categories",
        "users",
        ["expert_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_lesson_categories_expert_id", "lesson_categories", ["expert_id"])

    op.drop_constraint("lesson_categories_name_key", "lesson_categories", type_="unique")
    op.create_index(
        "uq_lesson_categories_shared_name",
        "lesson_categories",
        [sa.text("lower(name)")],
        unique=True,
        postgresql_where=sa.text("expert_id IS NULL"),
    )
    op.create_index(
        "uq_lesson_categories_expert_name",
        "lesson_categories",
        ["expert_id", sa.text("lower(name)")],
        unique=True,
        postgresql_where=sa.text("expert_id IS NOT NULL"),
    )


def downgrade() -> None:
    # Lưu ý: khôi phục unique toàn hệ thống sẽ THẤT BẠI nếu đã có hai danh mục trùng tên
    # (ví dụ của hai Expert khác nhau). Khi đó cần đổi tên thủ công trước khi downgrade.
    op.drop_index("uq_lesson_categories_expert_name", table_name="lesson_categories")
    op.drop_index("uq_lesson_categories_shared_name", table_name="lesson_categories")
    op.create_unique_constraint("lesson_categories_name_key", "lesson_categories", ["name"])

    op.drop_index("ix_lesson_categories_expert_id", table_name="lesson_categories")
    op.drop_constraint("fk_lesson_categories_expert_id_users", "lesson_categories", type_="foreignkey")
    op.drop_column("lesson_categories", "expert_id")
