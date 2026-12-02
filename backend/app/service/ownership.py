"""Quy tắc quyền sở hữu dữ liệu học tập — dùng chung cho mọi API Expert.

Chủ sở hữu luôn lấy từ user đã xác thực (JWT), không bao giờ từ dữ liệu client gửi lên.

- Danh mục (lesson_categories.expert_id):
    NULL      → danh mục dùng chung (Admin tạo, hoặc dữ liệu cũ chưa xác định chủ):
                mọi Expert xem và chọn được, chỉ Admin sửa / xóa.
    <user id> → danh mục riêng của Expert đó: chỉ chủ sở hữu (và Admin) xem / sửa / xóa.
- Bài học (lessons.creator_id): chỉ người tạo (và Admin) xem / sửa / xóa.
- Từ vựng: thuộc bài học cha (vocabularies.lesson_id) → quyền theo bài học cha.
Admin xem và quản lý được tất cả.
"""
from sqlalchemy import or_

from app.core.security import normalize_role_name
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory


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
