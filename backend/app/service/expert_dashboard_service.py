"""Số liệu Dashboard giảng viên: chủ đề (danh mục), bài học, từ vựng do giảng viên quản lý
và các chủ đề vừa cập nhật. Chỉ đếm nội dung của chính giảng viên đang đăng nhập."""
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.user import User
from app.models.vocabulary import Vocabulary


class ExpertDashboardService:
    def overview(self, db: Session, expert: User, recent_limit: int = 3) -> dict:
        category_count = db.query(func.count(LessonCategory.id)).filter(LessonCategory.expert_id == expert.id).scalar()
        lesson_count = db.query(func.count(Lesson.id)).filter(Lesson.creator_id == expert.id).scalar()
        vocab_rows = dict(
            db.query(Vocabulary.approval_status, func.count(Vocabulary.id))
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .filter(Lesson.creator_id == expert.id)
            .group_by(Vocabulary.approval_status)
            .all()
        )

        categories = (
            db.query(LessonCategory)
            .filter(LessonCategory.expert_id == expert.id)
            .order_by(LessonCategory.updated_at.desc(), LessonCategory.id.desc())
            .limit(recent_limit)
            .all()
        )
        ids = [category.id for category in categories]
        lessons_per = dict(
            db.query(Lesson.category_id, func.count(Lesson.id))
            .filter(Lesson.category_id.in_(ids or [0]), Lesson.creator_id == expert.id)
            .group_by(Lesson.category_id)
            .all()
        )
        words_per = dict(
            db.query(Lesson.category_id, func.count(Vocabulary.id))
            .join(Vocabulary, Vocabulary.lesson_id == Lesson.id)
            .filter(Lesson.category_id.in_(ids or [0]), Lesson.creator_id == expert.id)
            .group_by(Lesson.category_id)
            .all()
        )
        return {
            "category_count": category_count or 0,
            "lesson_count": lesson_count or 0,
            "vocabulary_count": sum(vocab_rows.values()),
            "approved_vocabulary_count": vocab_rows.get("approved", 0),
            "recent_categories": [
                {
                    "id": category.id,
                    "name": category.name,
                    "lesson_count": lessons_per.get(category.id, 0),
                    "vocabulary_count": words_per.get(category.id, 0),
                    "updated_at": category.updated_at,
                }
                for category in categories
            ],
        }


expert_dashboard_service = ExpertDashboardService()
