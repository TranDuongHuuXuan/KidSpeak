"""private categories per expert: move expert lessons out of admin categories

Revision ID: a4d8e2f6b1c3
Revises: 9c3a7e5d1f42
Create Date: 2026-12-03 23:00:00.000000

Bỏ cơ chế "danh mục dùng chung": từ nay Expert chỉ thấy danh mục của chính mình
(lesson_categories.expert_id = Expert); danh mục expert_id NULL chỉ còn là của Admin.

Bài học do Expert tạo nhưng đang nằm trong danh mục của Admin sẽ không còn hiện danh mục với
Expert đó. Migration này, với mỗi cặp (Expert, danh mục Admin) có bài học của Expert:
  1. Dùng danh mục riêng cùng tên của Expert nếu đã có, nếu chưa thì tạo bản sao
     (tên, mô tả, ảnh, thứ tự) thuộc Expert.
  2. Chuyển các bài học của Expert sang danh mục riêng đó.
  3. Chuyển học liệu của Expert đính kèm vào danh mục Admin (resource_usages, CATEGORY) sang
     danh mục riêng — bỏ qua nếu đã đính kèm sẵn ở đó.
Danh mục Admin và bài học của Admin giữ nguyên. Không xóa dữ liệu.

downgrade: không hoàn tác (không biết chắc bài nào từng ở danh mục Admin); để nguyên dữ liệu.
"""
from alembic import op
import sqlalchemy as sa

revision = "a4d8e2f6b1c3"
down_revision = "9c3a7e5d1f42"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    pairs = bind.execute(sa.text(
        """
        SELECT DISTINCT l.creator_id AS expert_id, c.id AS category_id
        FROM lessons l
        JOIN lesson_categories c ON c.id = l.category_id
        JOIN users u ON u.id = l.creator_id
        JOIN roles r ON r.id = u.role_id
        WHERE c.expert_id IS NULL AND upper(trim(r.name)) <> 'ADMIN'
        """
    )).fetchall()

    for expert_id, admin_category_id in pairs:
        source = bind.execute(
            sa.text('SELECT name, description, image, "order" FROM lesson_categories WHERE id = :id'),
            {"id": admin_category_id},
        ).one()
        private_id = bind.execute(
            sa.text("SELECT id FROM lesson_categories WHERE expert_id = :e AND lower(name) = lower(:n)"),
            {"e": expert_id, "n": source.name},
        ).scalar()
        if private_id is None:
            private_id = bind.execute(
                sa.text(
                    """
                    INSERT INTO lesson_categories (expert_id, name, description, image, "order", created_at, updated_at)
                    VALUES (:e, :n, :d, :img, :o, timezone('utc', now()), timezone('utc', now()))
                    RETURNING id
                    """
                ),
                {"e": expert_id, "n": source.name, "d": source.description, "img": source.image, "o": source.order},
            ).scalar()

        bind.execute(
            sa.text("UPDATE lessons SET category_id = :new WHERE creator_id = :e AND category_id = :old"),
            {"new": private_id, "e": expert_id, "old": admin_category_id},
        )
        bind.execute(
            sa.text(
                """
                UPDATE resource_usages ru SET target_id = :new
                FROM learning_resources lr
                WHERE lr.id = ru.resource_id
                  AND lr.expert_id = :e
                  AND ru.target_type = 'CATEGORY'
                  AND ru.target_id = :old
                  AND NOT EXISTS (
                      SELECT 1 FROM resource_usages dup
                      WHERE dup.resource_id = ru.resource_id
                        AND dup.target_type = 'CATEGORY'
                        AND dup.target_id = :new
                  )
                """
            ),
            {"new": private_id, "e": expert_id, "old": admin_category_id},
        )


def downgrade() -> None:
    # Không hoàn tác: dữ liệu đã chuyển sang danh mục riêng vẫn hợp lệ ở cả hai phiên bản.
    pass
