"""Quy tắc quyền sở hữu dữ liệu học tập — áp dụng cho mọi API Expert.

Chủ sở hữu luôn lấy từ user đã xác thực (JWT), không bao giờ từ dữ liệu client gửi lên.
KHÔNG có dữ liệu dùng chung giữa các Expert: mỗi Expert chỉ thấy và dùng dữ liệu của chính mình.

- Danh mục (lesson_categories.expert_id):
    <user id> → danh mục riêng của Expert đó: chỉ chủ sở hữu (và Admin) xem / chọn / sửa / xóa.
    NULL      → danh mục do Admin tạo: chỉ Admin thấy và dùng; Expert không thấy.
- Bài học (lessons.creator_id): chỉ người tạo (và Admin) xem / sửa / xóa.
- Từ vựng: thuộc bài học cha (vocabularies.lesson_id) → quyền theo bài học cha.
- Bài học trong lộ trình (learning_path_topics.lesson_id): Expert chỉ chọn được bài CỦA CHÍNH MÌNH
  đã duyệt, đang hoạt động (đã có âm thanh) và có ít nhất 1 từ vựng đã duyệt.
Admin xem và quản lý được tất cả.
"""
from sqlalchemy import select

from app.core.security import normalize_role_name
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.vocabulary import Vocabulary


def is_admin(user) -> bool:
    role = getattr(user, "role", None)
    return normalize_role_name(role.name if role else None) == "ADMIN"


# ── Danh mục ─────────────────────────────────────────────────────────────────
def visible_categories_condition(user):
    """Điều kiện SQL cho danh mục user được xem (None = không giới hạn)."""
    if is_admin(user):
        return None
    return LessonCategory.expert_id == user.id


def can_view_category(user, category) -> bool:
    return category is not None and (is_admin(user) or category.expert_id == user.id)


def can_edit_category(user, category) -> bool:
    return category is not None and (is_admin(user) or category.expert_id == user.id)


def new_category_owner(user) -> int | None:
    """Admin tạo danh mục của Admin (NULL); Expert tạo danh mục riêng của mình."""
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
def path_lesson_scope_condition(user):
    """Bài học Expert được đưa vào lộ trình: chỉ bài do chính Expert tạo."""
    return Lesson.creator_id == user.id


def lesson_ready_for_path_condition():
    """Bài học sẵn sàng cho học viên: đã duyệt, đang hoạt động, có ít nhất 1 từ vựng đã duyệt.

    Bài 0 từ không bao giờ hoàn thành được → chủ đề chính đó sẽ khóa mọi bài phía sau.
    """
    has_approved_word = (
        select(Vocabulary.id)
        .where(Vocabulary.lesson_id == Lesson.id, Vocabulary.approval_status == "approved")
        .exists()
    )
    return (Lesson.approval_status == "approved") & Lesson.is_active.is_(True) & has_approved_word


def selectable_path_lessons_condition(user):
    """Điều kiện SQL cho bài học Expert được đưa vào lộ trình học tập."""
    return path_lesson_scope_condition(user) & lesson_ready_for_path_condition()
