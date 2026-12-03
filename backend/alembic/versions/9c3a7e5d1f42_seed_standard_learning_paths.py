"""seed 3 standard learning paths for existing experts

Revision ID: 9c3a7e5d1f42
Revises: 8b2f6d4c0e31
Create Date: 2026-12-03 21:00:00.000000

Giảng viên được duyệt từ nay sẽ tự có 3 lộ trình chuẩn (ExpertUpgradeService.activate).
Migration này bổ sung cho các giảng viên ĐÃ có trước đó. Chạy lại an toàn: chỉ thêm cấp còn thiếu.
"""
from alembic import op

revision = "9c3a7e5d1f42"
down_revision = "8b2f6d4c0e31"
branch_labels = None
depends_on = None

LEVELS = (("BASIC", "Lộ trình Cơ bản"), ("INTERMEDIATE", "Lộ trình Trung cấp"), ("ADVANCED", "Lộ trình Nâng cao"))


def upgrade() -> None:
    for level, title in LEVELS:
        op.execute(
            f"""
            INSERT INTO learning_paths (expert_id, path_type, level, title, status)
            SELECT u.id, 'STANDARD', '{level}', '{title}', 'ACTIVE'
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE upper(r.name) = 'EXPERT'
              AND NOT EXISTS (
                  SELECT 1 FROM learning_paths lp
                  WHERE lp.expert_id = u.id AND lp.path_type = 'STANDARD' AND lp.level = '{level}'
              )
            """
        )


def downgrade() -> None:
    # Chỉ xóa lộ trình chuẩn còn rỗng và chưa có học sinh — không đụng tới dữ liệu đã dùng.
    op.execute(
        """
        DELETE FROM learning_paths lp
        WHERE lp.path_type = 'STANDARD'
          AND NOT EXISTS (SELECT 1 FROM learning_path_topics t WHERE t.path_id = lp.id)
          AND NOT EXISTS (SELECT 1 FROM student_learning_paths s WHERE s.path_id = lp.id)
        """
    )
