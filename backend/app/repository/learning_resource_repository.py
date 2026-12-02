from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.models.learning_resource import LearningResource
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.resource_usage import TARGET_LESSON, TARGET_VOCABULARY, ResourceUsage
from app.models.vocabulary import Vocabulary

# Trạng thái suy ra từ dữ liệu (không có cột trạng thái riêng)
STATUS_UNUSED = "UNUSED"      # chưa gắn vào bài học / từ vựng nào
STATUS_IN_USE = "IN_USE"      # đã có ít nhất một resource_usages
STATUS_REJECTED = "REJECTED"  # reject_status = true
STATUSES = (STATUS_UNUSED, STATUS_IN_USE, STATUS_REJECTED)


def _usage_matching(condition):
    return exists().where(and_(ResourceUsage.resource_id == LearningResource.id, condition))


class LearningResourceRepository:
    @staticmethod
    def add(db: Session, resource: LearningResource) -> LearningResource:
        db.add(resource)
        db.flush()
        return resource

    @staticmethod
    def list_for_expert(
        db: Session,
        expert_id: int,
        *,
        resource_type: str | None = None,
        status: str | None = None,
        category_id: int | None = None,
        lesson_id: int | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[LearningResource], int]:
        query = db.query(LearningResource).filter(LearningResource.expert_id == expert_id)
        if resource_type:
            query = query.filter(LearningResource.resource_type == resource_type)
        if search:
            query = query.filter(LearningResource.name.ilike(f"%{search}%"))

        has_usage = exists().where(ResourceUsage.resource_id == LearningResource.id)
        if status == STATUS_REJECTED:
            query = query.filter(LearningResource.reject_status.is_(True))
        elif status == STATUS_IN_USE:
            query = query.filter(LearningResource.reject_status.is_(False), has_usage)
        elif status == STATUS_UNUSED:
            query = query.filter(LearningResource.reject_status.is_(False), ~has_usage)

        if lesson_id is not None:
            vocab_ids = select(Vocabulary.id).where(Vocabulary.lesson_id == lesson_id)
            query = query.filter(_usage_matching(or_(
                and_(ResourceUsage.target_type == TARGET_LESSON, ResourceUsage.target_id == lesson_id),
                and_(ResourceUsage.target_type == TARGET_VOCABULARY, ResourceUsage.target_id.in_(vocab_ids)),
            )))
        if category_id is not None:
            lesson_ids = select(Lesson.id).where(Lesson.category_id == category_id)
            vocab_ids = (
                select(Vocabulary.id)
                .join(Lesson, Lesson.id == Vocabulary.lesson_id)
                .where(Lesson.category_id == category_id)
            )
            query = query.filter(_usage_matching(or_(
                and_(ResourceUsage.target_type == TARGET_LESSON, ResourceUsage.target_id.in_(lesson_ids)),
                and_(ResourceUsage.target_type == TARGET_VOCABULARY, ResourceUsage.target_id.in_(vocab_ids)),
            )))

        total = query.count()
        rows = (
            query.order_by(LearningResource.created_at.desc(), LearningResource.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return rows, total

    @staticmethod
    def count_by_type(db: Session, expert_id: int) -> dict[str, int]:
        rows = (
            db.query(LearningResource.resource_type, func.count(LearningResource.id))
            .filter(LearningResource.expert_id == expert_id)
            .group_by(LearningResource.resource_type)
            .all()
        )
        return {resource_type: count for resource_type, count in rows}

    @staticmethod
    def usages_for(db: Session, resource_ids: list[int]) -> list[ResourceUsage]:
        if not resource_ids:
            return []
        return (
            db.query(ResourceUsage)
            .filter(ResourceUsage.resource_id.in_(resource_ids))
            .order_by(ResourceUsage.created_at.asc(), ResourceUsage.id.asc())
            .all()
        )

    @staticmethod
    def lesson_targets(db: Session, lesson_ids: set[int]) -> dict[int, tuple]:
        """lesson_id → (lesson_title, category_id, category_name)."""
        if not lesson_ids:
            return {}
        rows = (
            db.query(Lesson.id, Lesson.title, LessonCategory.id, LessonCategory.name)
            .outerjoin(LessonCategory, LessonCategory.id == Lesson.category_id)
            .filter(Lesson.id.in_(lesson_ids))
            .all()
        )
        return {row[0]: row[1:] for row in rows}

    @staticmethod
    def vocabulary_targets(db: Session, vocabulary_ids: set[int]) -> dict[int, tuple]:
        """vocabulary_id → (word, lesson_id, lesson_title, category_id, category_name)."""
        if not vocabulary_ids:
            return {}
        rows = (
            db.query(Vocabulary.id, Vocabulary.word, Lesson.id, Lesson.title, LessonCategory.id, LessonCategory.name)
            .outerjoin(Lesson, Lesson.id == Vocabulary.lesson_id)
            .outerjoin(LessonCategory, LessonCategory.id == Lesson.category_id)
            .filter(Vocabulary.id.in_(vocabulary_ids))
            .all()
        )
        return {row[0]: row[1:] for row in rows}


learning_resource_repository = LearningResourceRepository()
