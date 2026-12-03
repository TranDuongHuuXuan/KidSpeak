"""Quy tắc quyền sở hữu dữ liệu học tập — dùng chung cho mọi API Expert.

Chủ sở hữu luôn lấy từ user đã xác thực (JWT), không bao giờ từ dữ liệu client gửi lên.

- Danh mục (lesson_categories.expert_id):
    NULL      → danh mục dùng chung (Admin tạo, hoặc dữ liệu cũ chưa xác định chủ):
                mọi Expert xem và chọn được, chỉ Admin sửa / xóa.
    <user id> → danh mục riêng của Expert đó: chỉ chủ sở hữu (và Admin) xem / sửa / xóa.
- Bài học (lessons.creator_id): chỉ người tạo (và Admin) xem / sửa / xóa.
- Từ vựng: thuộc bài học cha (vocabularies.lesson_id) → quyền theo bài học cha.
- Bài học trong lộ trình (learning_path_topics.lesson_id): Expert chỉ chọn được bài đã duyệt &
  đang hoạt động, là bài của chính mình hoặc bài dùng chung (do Admin tạo / chưa rõ người tạo).
Admin xem và quản lý được tất cả.
"""
from sqlalchemy import func, or_, select

from app.core.security import normalize_role_name
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.role import Role
from app.models.user import User


def is_admin(user) -> bool:
    role = getattr(user, "role", None)
    return normalize_role_name(role.name if role else None) == "ADMIN"


# ── Danh mục ─────────────────────────────────────────────────────────────────
def visible_categories_condition(user):
    """Điều kiện SQL cho danh mục user được xem (None = không giới hạn)."""
    if is_admin(user):
        return None
    return or_(LessonCategory.expert_id.is_(None), LessonCategory.expert_id == user.id)


def can_view_category(user, category) -> bool:
    return category is not None and (
        is_admin(user) or category.expert_id is None or category.expert_id == user.id
    )


def can_edit_category(user, category) -> bool:
    return category is not None and (is_admin(user) or category.expert_id == user.id)


def new_category_owner(user) -> int | None:
    """Admin tạo danh mục dùng chung; Expert tạo danh mục riêng của mình."""
    return None if is_admin(user) else user.id


# ── Bài học / từ vựng ────────────────────────────────────────────────────────
def owned_lessons_condition(user):
    """Điều kiện SQL cho bài học user được quản lý (None = không giới hạn)."""
    if is_admin(user):
        return None
    return Lesson.creator_id == user.id


def can_manage_lesson(user, lesson) -> bool:
    return lesson is not None and (is_admin(user) or lesson.creator_id == user.id)


# ── Bài học chọn được cho lộ trình ───────────────────────────────────────────
def selectable_path_lessons_condition(user):
    """Điều kiện SQL cho bài học Expert được đưa vào lộ trình học tập."""
    admin_ids = select(User.id).join(Role, Role.id == User.role_id).where(func.upper(func.trim(Role.name)) == "ADMIN")
    return (
        (Lesson.approval_status == "approved")
        & Lesson.is_active.is_(True)
        & or_(
            Lesson.creator_id == user.id,
            Lesson.creator_id.is_(None),
            Lesson.creator_id.in_(admin_ids),
        )
    )
