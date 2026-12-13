"""Nghiệp vụ "Đăng ký giáo viên học tập" phía học viên.

Quy tắc:
- Danh sách chỉ gồm tài khoản role EXPERT đang hoạt động, cộng thêm giảng viên mà học viên ĐÃ tham gia
  (kể cả khi giảng viên tạm ngưng — để học viên vẫn thấy trạng thái của mình).
- Học viên chỉ xem được bài học CÔNG KHAI: đã duyệt và đang hoạt động (giống GET /student/lessons),
  và chỉ từ vựng đã duyệt. Bài riêng tư / chưa duyệt → 404, không lộ nội dung.
- Danh mục được suy ra từ các bài công khai của giảng viên → danh mục rỗng không hiện.
- Điểm đánh giá (rating_average, rating_count) tính từ đánh giá đang hiển thị (expert_review_service).
- Đăng ký = tạo liên kết student_teachers ngay (không cần giảng viên duyệt). Idempotent: đã tham gia
  thì trả lại trạng thái, không tạo trùng. Khóa dòng giảng viên (FOR UPDATE) để hai request đồng thời
  không tạo hai liên kết (bảng không có ràng buộc unique).
"""
import logging
from math import ceil

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.notification import Notification
from app.models.role import Role
from app.models.student_teacher import StudentTeacher
from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.service.expert_review_service import experts_with_min_rating, rating_stats
from app.service.media_storage_service import media_storage_service
from app.utils.avatar_url import resolve_avatar_url

logger = logging.getLogger(__name__)

ENROLLED = "ENROLLED"
NOT_ENROLLED = "NONE"


class StudentExpertError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _public_lesson_condition():
    """Bài học học viên được xem: đã duyệt và đang hoạt động."""
    return (Lesson.approval_status == "approved") & Lesson.is_active.is_(True)


def _signed_url(object_key: str | None) -> str | None:
    if not object_key:
        return None
    try:
        return media_storage_service.get_file_url(object_key)
    except Exception:  # file mất / MinIO lỗi → không có ảnh, không làm hỏng cả response
        logger.warning("Could not sign media URL for %s", object_key)
        return None


def _approved_word_counts(db: Session, lesson_ids) -> dict[int, int]:
    if not lesson_ids:
        return {}
    return dict(
        db.query(Vocabulary.lesson_id, func.count(Vocabulary.id))
        .filter(Vocabulary.lesson_id.in_(lesson_ids), Vocabulary.approval_status == "approved")
        .group_by(Vocabulary.lesson_id)
        .all()
    )


class StudentExpertService:
    # ── Hỗ trợ ───────────────────────────────────────────────────────────────
    @staticmethod
    def _expert_query(db: Session):
        return db.query(User).join(Role, Role.id == User.role_id).filter(func.upper(func.trim(Role.name)) == "EXPERT")

    @staticmethod
    def _enrolled_ids(db: Session, student_id: int) -> set[int]:
        return {
            teacher_id
            for (teacher_id,) in db.query(StudentTeacher.teacher_id).filter(StudentTeacher.student_id == student_id)
        }

    def _visible_expert(self, db: Session, student: User, expert_id: int) -> User:
        expert = self._expert_query(db).filter(User.id == expert_id).first()
        if expert is None:
            raise StudentExpertError("Không tìm thấy giảng viên.", 404)
        if not expert.is_active and expert_id not in self._enrolled_ids(db, student.id):
            raise StudentExpertError("Không tìm thấy giảng viên.", 404)
        return expert

    @staticmethod
    def _stats(db: Session, expert_ids: list[int]) -> dict[int, dict[str, int]]:
        """Số danh mục, bài công khai và học viên của nhiều giảng viên — 2 truy vấn gộp."""
        stats = {
            eid: {"category_count": 0, "lesson_count": 0, "student_count": 0,
                  "rating_average": None, "rating_count": 0}
            for eid in expert_ids
        }
        if not expert_ids:
            return stats
        for creator_id, lessons, categories in (
            db.query(Lesson.creator_id, func.count(Lesson.id), func.count(func.distinct(Lesson.category_id)))
            .filter(Lesson.creator_id.in_(expert_ids), _public_lesson_condition())
            .group_by(Lesson.creator_id)
        ):
            stats[creator_id]["lesson_count"] = lessons
            stats[creator_id]["category_count"] = categories
        for teacher_id, students in (
            db.query(StudentTeacher.teacher_id, func.count(func.distinct(StudentTeacher.student_id)))
            .filter(StudentTeacher.teacher_id.in_(expert_ids))
            .group_by(StudentTeacher.teacher_id)
        ):
            stats[teacher_id]["student_count"] = students
        for expert_id, rating in rating_stats(db, expert_ids).items():
            stats[expert_id].update(rating)
        return stats

    @staticmethod
    def _expert_data(expert: User, stats: dict, enrolled: bool) -> dict:
        return {
            "id": expert.id,
            "full_name": expert.full_name,
            "email": expert.email,
            "avatar_url": resolve_avatar_url(expert.id, expert.avatar),
            "specialty": expert.specialty,
            "bio": expert.bio,
            "is_active": bool(expert.is_active),
            **stats,
            "enrollment_status": ENROLLED if enrolled else NOT_ENROLLED,
            "can_reenroll": None,
        }

    @staticmethod
    def _lesson_data(lesson: Lesson, word_count: int) -> dict:
        return {
            "id": lesson.id,
            "title": lesson.title,
            "description": lesson.description,
            "image": _signed_url(lesson.image),
            "level": lesson.level,
            "vocabulary_count": word_count,
        }

    # ── GET /student/experts ─────────────────────────────────────────────────
    def list_experts(
        self, db: Session, student: User, search: str | None, skip: int, limit: int,
        min_rating: float | None = None,
    ):
        enrolled = self._enrolled_ids(db, student.id)
        query = self._expert_query(db)
        query = query.filter(User.is_active.is_(True) | User.id.in_(enrolled or [0]))
        if search and search.strip():
            query = query.filter(User.full_name.ilike(f"%{search.strip()}%"))
        if min_rating:
            query = query.filter(User.id.in_(experts_with_min_rating(db, min_rating)))
        total = query.count()
        experts = query.order_by(User.full_name.asc(), User.id.asc()).offset(skip).limit(limit).all()
        stats = self._stats(db, [e.id for e in experts])
        data = [self._expert_data(e, stats[e.id], e.id in enrolled) for e in experts]
        pages = ceil(total / limit) if total else 0
        page = skip // limit + 1
        pagination = {
            "skip": skip, "limit": limit, "total": total, "current_page": page,
            "total_pages": pages, "has_next": skip + limit < total, "has_prev": skip > 0,
        }
        return data, pagination

    # ── GET /student/experts/{id} ────────────────────────────────────────────
    def get_expert(self, db: Session, student: User, expert_id: int) -> dict:
        expert = self._visible_expert(db, student, expert_id)
        enrolled = expert_id in self._enrolled_ids(db, student.id)
        stats = self._stats(db, [expert_id])[expert_id]
        rows = (
            db.query(LessonCategory, func.count(Lesson.id))
            .join(Lesson, Lesson.category_id == LessonCategory.id)
            .filter(Lesson.creator_id == expert_id, _public_lesson_condition())
            .group_by(LessonCategory.id)
            .order_by(LessonCategory.order.asc(), LessonCategory.name.asc())
            .all()
        )
        categories = [
            {
                "id": category.id,
                "name": category.name,
                "description": category.description,
                "image": _signed_url(category.image),
                "lesson_count": count,
            }
            for category, count in rows
        ]
        return {**self._expert_data(expert, stats, enrolled), "categories": categories}

    # ── GET /student/experts/{id}/categories/{cid}/lessons ───────────────────
    def list_category_lessons(self, db: Session, student: User, expert_id: int, category_id: int) -> list[dict]:
        self._visible_expert(db, student, expert_id)
        lessons = (
            db.query(Lesson)
            .filter(Lesson.creator_id == expert_id, Lesson.category_id == category_id, _public_lesson_condition())
            .order_by(Lesson.order.asc(), Lesson.id.asc())
            .all()
        )
        if not lessons:
            # Danh mục không có bài công khai của giảng viên này → coi như không tồn tại.
            raise StudentExpertError("Không tìm thấy danh mục.", 404)
        counts = _approved_word_counts(db, [lesson.id for lesson in lessons])
        return [self._lesson_data(lesson, counts.get(lesson.id, 0)) for lesson in lessons]

    # ── GET /student/experts/{id}/lessons/{lid} ──────────────────────────────
    def lesson_preview(self, db: Session, student: User, expert_id: int, lesson_id: int) -> dict:
        self._visible_expert(db, student, expert_id)
        lesson = (
            db.query(Lesson)
            .filter(Lesson.id == lesson_id, Lesson.creator_id == expert_id, _public_lesson_condition())
            .first()
        )
        if lesson is None:
            raise StudentExpertError("Bài học chưa được công bố hoặc không còn khả dụng.", 404)
        words = (
            db.query(Vocabulary)
            .filter(Vocabulary.lesson_id == lesson.id, Vocabulary.approval_status == "approved")
            .order_by(Vocabulary.order.asc(), Vocabulary.id.asc())
            .all()
        )
        return {
            **self._lesson_data(lesson, len(words)),
            "vocabularies": [
                {"id": w.id, "word": w.word, "pronunciation": w.pronunciation, "image_url": _signed_url(w.image_url)}
                for w in words
            ],
        }

    # ── POST /student/experts/{id}/enroll ────────────────────────────────────
    def enroll(self, db: Session, student: User, expert_id: int) -> dict:
        # of=User: chỉ khóa dòng giảng viên, không khóa dòng roles (nếu khóa cả roles thì mọi lượt
        # đăng ký của mọi giảng viên phải xếp hàng chung).
        expert = self._expert_query(db).filter(User.id == expert_id).with_for_update(of=User).first()
        if expert is None:
            raise StudentExpertError("Không tìm thấy giảng viên.", 404)
        existing = (
            db.query(StudentTeacher.id)
            .filter(StudentTeacher.teacher_id == expert_id, StudentTeacher.student_id == student.id)
            .first()
        )
        if existing:
            db.rollback()  # nhả khóa
            return {"expert_id": expert_id, "enrollment_status": ENROLLED, "created": False}
        if not expert.is_active:
            raise StudentExpertError("Giảng viên đang tạm ngưng hoạt động, chưa thể đăng ký.", 409)

        db.add(StudentTeacher(teacher_id=expert_id, student_id=student.id))
        db.add(Notification(
            user_id=expert_id,
            title="Có học viên mới tham gia lớp",
            content=f"{student.full_name} vừa đăng ký tham gia lớp của bạn. Hãy xếp cấp độ đầu vào cho học viên.",
            type="student_enrollment",
            url=f"/expert/students/{student.id}/learning-paths",
        ))
        db.commit()
        return {"expert_id": expert_id, "enrollment_status": ENROLLED, "created": True}


student_expert_service = StudentExpertService()
