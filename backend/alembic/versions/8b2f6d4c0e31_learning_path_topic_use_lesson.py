"""learning path topics: category_id -> lesson_id

Revision ID: 8b2f6d4c0e31
Revises: 7a1e5c3b9d20
Create Date: 2026-12-03 20:00:00.000000

"Chủ đề" trong lộ trình là một bài học (lessons), không phải loại chủ đề (lesson_categories).
Đổi khóa ngoại ở learning_path_topics và student_topic_progress sang lessons.id.

Hai bảng này chưa có API ghi dữ liệu nên dự kiến rỗng. Nếu đã có dòng nào thì việc thêm cột
NOT NULL sẽ báo lỗi (dừng an toàn, không mất dữ liệu ngầm) — khi đó xóa dữ liệu thử rồi chạy lại.
"""
from alembic import op
import sqlalchemy as sa

revision = "8b2f6d4c0e31"
down_revision = "7a1e5c3b9d20"
branch_labels = None
depends_on = None

# (bảng, cột còn lại trong unique, tên unique cũ, tên unique mới, tên index cũ, tên index mới)
TABLES = [
    (
        "learning_path_topics",
        "path_id",
        "uq_learning_path_topics_path_category",
        "uq_learning_path_topics_path_lesson",
        "ix_learning_path_topics_category_id",
        "ix_learning_path_topics_lesson_id",
    ),
    (
        "student_topic_progress",
        "student_id",
        "uq_student_topic_progress_student_category",
        "uq_student_topic_progress_student_lesson",
        "ix_student_topic_progress_category_id",
        "ix_student_topic_progress_lesson_id",
    ),
]


def _swap(table, other_col, old_uq, new_uq, old_ix, new_ix, old_col, new_col, ref_table):
    op.drop_index(old_ix, table_name=table)
    op.drop_constraint(old_uq, table, type_="unique")
    op.drop_column(table, old_col)  # khóa ngoại cũ bị xóa theo cột

    op.add_column(table, sa.Column(new_col, sa.Integer(), nullable=False))
    op.create_foreign_key(
        f"fk_{table}_{new_col}_{ref_table}",
        table,
        ref_table,
        [new_col],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(new_uq, table, [other_col, new_col])
    op.create_index(new_ix, table, [new_col])


def upgrade() -> None:
    for table, other_col, old_uq, new_uq, old_ix, new_ix in TABLES:
        _swap(table, other_col, old_uq, new_uq, old_ix, new_ix, "category_id", "lesson_id", "lessons")


def downgrade() -> None:
    for table, other_col, old_uq, new_uq, old_ix, new_ix in TABLES:
        _swap(table, other_col, new_uq, old_uq, new_ix, old_ix, "lesson_id", "category_id", "lesson_categories")
