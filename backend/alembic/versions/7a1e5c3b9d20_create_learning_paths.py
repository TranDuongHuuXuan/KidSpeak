"""create learning paths (lộ trình học tập) + student progress

Revision ID: 7a1e5c3b9d20
Revises: db136f4b916b
Create Date: 2026-12-03 18:00:00.000000

- learning_paths: lộ trình STANDARD (1 / expert / level, partial unique index) hoặc PERSONAL
  (gắn student_id). Giới hạn 3 lộ trình cá nhân chưa lưu trữ / (expert, student) kiểm tra ở service.
- learning_path_topics: chủ đề trong lộ trình, có thứ tự và cờ is_optional (chủ đề mở rộng).
- student_learning_paths: học sinh được gán lộ trình + trạng thái, % tiến độ, chủ đề hiện tại.
- student_topic_progress: tiến độ của học sinh trên từng chủ đề (dùng chung giữa các lộ trình).
- practice_suggestions.path_id: gợi ý luyện tập có thể gắn với một lộ trình (nullable).

Ngưỡng điểm (lên cấp ≥ 70, từ xong khi điểm cao nhất ≥ 50) nằm ở config, không lưu DB.
"""
from alembic import op
import sqlalchemy as sa

revision = "7a1e5c3b9d20"
down_revision = "db136f4b916b"
branch_labels = None
depends_on = None

UTC_NOW = sa.text("timezone('utc', now())")


def upgrade() -> None:
    # ── learning_paths ───────────────────────────────────────────────────────
    op.create_table(
        "learning_paths",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("expert_id", sa.Integer(), nullable=False),
        sa.Column("path_type", sa.String(20), nullable=False),
        sa.Column("level", sa.String(20), nullable=True),
        sa.Column("student_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("goal", sa.Text(), nullable=True),
        sa.Column("duration", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="DRAFT"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=UTC_NOW),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=UTC_NOW),
        sa.CheckConstraint("path_type IN ('STANDARD', 'PERSONAL')", name="ck_learning_paths_path_type"),
        sa.CheckConstraint(
            "level IS NULL OR level IN ('BASIC', 'INTERMEDIATE', 'ADVANCED')",
            name="ck_learning_paths_level",
        ),
        sa.CheckConstraint("status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')", name="ck_learning_paths_status"),
        sa.CheckConstraint(
            "(path_type = 'STANDARD' AND student_id IS NULL AND level IS NOT NULL) "
            "OR (path_type = 'PERSONAL' AND student_id IS NOT NULL)",
            name="ck_learning_paths_type_fields",
        ),
        sa.CheckConstraint("duration IS NULL OR duration > 0", name="ck_learning_paths_duration"),
        sa.ForeignKeyConstraint(["expert_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learning_paths_id", "learning_paths", ["id"])
    op.create_index("ix_learning_paths_student_id", "learning_paths", ["student_id"])
    op.create_index("ix_learning_paths_expert_student", "learning_paths", ["expert_id", "student_id"])
    op.create_index(
        "uq_learning_paths_standard_level",
        "learning_paths",
        ["expert_id", "level"],
        unique=True,
        postgresql_where=sa.text("path_type = 'STANDARD'"),
    )

    # ── learning_path_topics ─────────────────────────────────────────────────
    op.create_table(
        "learning_path_topics",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("path_id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_optional", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=UTC_NOW),
        sa.ForeignKeyConstraint(["path_id"], ["learning_paths.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id"], ["lesson_categories.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("path_id", "category_id", name="uq_learning_path_topics_path_category"),
    )
    op.create_index("ix_learning_path_topics_id", "learning_path_topics", ["id"])
    op.create_index("ix_learning_path_topics_category_id", "learning_path_topics", ["category_id"])

    # ── student_learning_paths ───────────────────────────────────────────────
    op.create_table(
        "student_learning_paths",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("path_id", sa.Integer(), nullable=False),
        sa.Column("expert_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="NOT_STARTED"),
        sa.Column("progress", sa.Float(), nullable=False, server_default=sa.text("0")),
        sa.Column("current_topic_id", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=UTC_NOW),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=UTC_NOW),
        sa.CheckConstraint(
            "status IN ('NOT_STARTED', 'IN_PROGRESS', 'COMPLETED', 'SKIPPED', 'ARCHIVED')",
            name="ck_student_learning_paths_status",
        ),
        sa.CheckConstraint("progress >= 0 AND progress <= 100", name="ck_student_learning_paths_progress"),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["expert_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["path_id"], ["learning_paths.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["current_topic_id"], ["learning_path_topics.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "path_id", name="uq_student_learning_paths_student_path"),
    )
    op.create_index("ix_student_learning_paths_id", "student_learning_paths", ["id"])
    op.create_index("ix_student_learning_paths_path_id", "student_learning_paths", ["path_id"])
    op.create_index("ix_student_learning_paths_expert_id", "student_learning_paths", ["expert_id"])
    op.create_index(
        "ix_student_learning_paths_student_expert",
        "student_learning_paths",
        ["student_id", "expert_id"],
    )

    # ── student_topic_progress ───────────────────────────────────────────────
    op.create_table(
        "student_topic_progress",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("completed_words", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_words", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("avg_score", sa.Float(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="NOT_STARTED"),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=UTC_NOW),
        sa.CheckConstraint(
            "status IN ('NOT_STARTED', 'IN_PROGRESS', 'COMPLETED')",
            name="ck_student_topic_progress_status",
        ),
        sa.CheckConstraint(
            "completed_words >= 0 AND total_words >= 0 AND completed_words <= total_words",
            name="ck_student_topic_progress_words",
        ),
        sa.ForeignKeyConstraint(["student_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id"], ["lesson_categories.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "category_id", name="uq_student_topic_progress_student_category"),
    )
    op.create_index("ix_student_topic_progress_id", "student_topic_progress", ["id"])
    op.create_index("ix_student_topic_progress_category_id", "student_topic_progress", ["category_id"])

    # ── practice_suggestions.path_id ─────────────────────────────────────────
    op.add_column("practice_suggestions", sa.Column("path_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_practice_suggestions_path_id_learning_paths",
        "practice_suggestions",
        "learning_paths",
        ["path_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_practice_suggestions_path_id", "practice_suggestions", ["path_id"])


def downgrade() -> None:
    op.drop_index("ix_practice_suggestions_path_id", table_name="practice_suggestions")
    op.drop_constraint(
        "fk_practice_suggestions_path_id_learning_paths", "practice_suggestions", type_="foreignkey"
    )
    op.drop_column("practice_suggestions", "path_id")

    op.drop_index("ix_student_topic_progress_category_id", table_name="student_topic_progress")
    op.drop_index("ix_student_topic_progress_id", table_name="student_topic_progress")
    op.drop_table("student_topic_progress")

    op.drop_index("ix_student_learning_paths_student_expert", table_name="student_learning_paths")
    op.drop_index("ix_student_learning_paths_expert_id", table_name="student_learning_paths")
    op.drop_index("ix_student_learning_paths_path_id", table_name="student_learning_paths")
    op.drop_index("ix_student_learning_paths_id", table_name="student_learning_paths")
    op.drop_table("student_learning_paths")

    op.drop_index("ix_learning_path_topics_category_id", table_name="learning_path_topics")
    op.drop_index("ix_learning_path_topics_id", table_name="learning_path_topics")
    op.drop_table("learning_path_topics")

    op.drop_index("uq_learning_paths_standard_level", table_name="learning_paths")
    op.drop_index("ix_learning_paths_expert_student", table_name="learning_paths")
    op.drop_index("ix_learning_paths_student_id", table_name="learning_paths")
    op.drop_index("ix_learning_paths_id", table_name="learning_paths")
    op.drop_table("learning_paths")
