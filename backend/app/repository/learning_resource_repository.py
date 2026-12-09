from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.orm import Session

from app.models.learning_resource import LearningResource
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.resource_usage import (
    TARGET_CATEGORY,
    TARGET_LESSON,
    TARGET_VOCABULARY,
    USAGE_PENDING,
    ResourceUsage,
)
from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.service.ownership import owned_lessons_condition, visible_categories_condition

STATUS_UNUSED = "UNUSED"  # chưa đính kèm vào đâu
REVIEW_TYPES = ("IMAGE", "AUDIO", "VIDEO")  # chỉ các loại này được đính kèm và cần Admin duyệt


def _usage_matching(condition):
    return exists().where(and_(ResourceUsage.resource_id == LearningResource.id, condition))


def _latest_usage_status():
    """Trạng thái của lần đính kèm / gửi duyệt gần nhất của học liệu (subquery tương quan)."""
    return (
        select(ResourceUsage.status)
        .where(ResourceUsage.resource_id == LearningResource.id)
        .order_by(ResourceUsage.submitted_at.desc(), ResourceUsage.id.desc())
        .limit(1)
        .correlate(LearningResource)
        .scalar_subquery()
    )


class LearningResourceRepository:
    @staticmethod
    def add(db: Session, instance):
        db.add(instance)
        db.flush()
        return instance

    # ── Học liệu của Expert ─────────────────────────────────────────────────
    @staticmethod
    def get_owned(db: Session, resource_id: int, expert_id: int) -> LearningResource | None:
        return (
            db.query(LearningResource)
            .filter(LearningResource.id == resource_id, LearningResource.expert_id == expert_id)
            .first()
        )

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

        if status == STATUS_UNUSED:
            query = query.filter(~exists().where(ResourceUsage.resource_id == LearningResource.id))
        elif status:
            query = query.filter(_latest_usage_status() == status)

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
                and_(ResourceUsage.target_type == TARGET_CATEGORY, ResourceUsage.target_id == category_id),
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

    # ── Đính kèm ────────────────────────────────────────────────────────────
    @staticmethod
    def usages_for(db: Session, resource_ids: list[int]) -> list[ResourceUsage]:
        """Các lần đính kèm, mới gửi duyệt trước."""
        if not resource_ids:
            return []
        return (
            db.query(ResourceUsage)
            .filter(ResourceUsage.resource_id.in_(resource_ids))
            .order_by(ResourceUsage.submitted_at.desc(), ResourceUsage.id.desc())
            .all()
        )

    @staticmethod
    def latest_usage(db: Session, resource_id: int) -> ResourceUsage | None:
        return (
            db.query(ResourceUsage)
            .filter(ResourceUsage.resource_id == resource_id)
            .order_by(ResourceUsage.submitted_at.desc(), ResourceUsage.id.desc())
            .first()
        )

    @staticmethod
    def find_usage(db: Session, resource_id: int, target_type: str, target_id: int) -> ResourceUsage | None:
        return (
            db.query(ResourceUsage)
            .filter(
                ResourceUsage.resource_id == resource_id,
                ResourceUsage.target_type == target_type,
                ResourceUsage.target_id == target_id,
            )
            .first()
        )

    @staticmethod
    def get_usage_owned(db: Session, usage_id: int, expert_id: int) -> ResourceUsage | None:
        return (
            db.query(ResourceUsage)
            .join(LearningResource, LearningResource.id == ResourceUsage.resource_id)
            .filter(ResourceUsage.id == usage_id, LearningResource.expert_id == expert_id)
            .first()
        )

    @staticmethod
    def target_accessible(db: Session, target_type: str, target_id: int, user) -> bool:
        """Đích đính kèm tồn tại VÀ user được dùng nó (quy tắc chung: app/service/ownership.py):
        chủ đề của mình; bài học / từ vựng thuộc bài học của mình."""
        if target_type == TARGET_CATEGORY:
            query = db.query(LessonCategory.id).filter(LessonCategory.id == target_id)
            condition = visible_categories_condition(user)
        elif target_type == TARGET_LESSON:
            query = db.query(Lesson.id).filter(Lesson.id == target_id)
            condition = owned_lessons_condition(user)
        else:
            query = (
                db.query(Vocabulary.id)
                .join(Lesson, Lesson.id == Vocabulary.lesson_id)
                .filter(Vocabulary.id == target_id)
            )
            condition = owned_lessons_condition(user)
        if condition is not None:
            query = query.filter(condition)
        return query.first() is not None

    @staticmethod
    def vocabularies_in_category(
        db: Session, category_id: int, user, search: str | None = None, limit: int = 200, lesson_id: int | None = None,
    ) -> list[tuple]:
        """(vocab_id, word, pronunciation, lesson_id, lesson_title) trong các bài học CỦA user thuộc chủ đề
        (lesson_id: chỉ một bài học trong chủ đề đó)."""
        query = (
            db.query(Vocabulary.id, Vocabulary.word, Vocabulary.pronunciation, Lesson.id, Lesson.title)
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .filter(Lesson.category_id == category_id)
        )
        if lesson_id is not None:
            query = query.filter(Lesson.id == lesson_id)
        owned = owned_lessons_condition(user)
        if owned is not None:
            query = query.filter(owned)
        if search:
            query = query.filter(Vocabulary.word.ilike(f"%{search}%"))
        return (
            query.order_by(Lesson.order.asc(), Lesson.id.asc(), Vocabulary.order.asc(), Vocabulary.id.asc())
            .limit(limit)
            .all()
        )

    # ── Tên hiển thị của đích đính kèm ──────────────────────────────────────
    @staticmethod
    def category_targets(db: Session, category_ids: set[int]) -> dict[int, str]:
        if not category_ids:
            return {}
        rows = db.query(LessonCategory.id, LessonCategory.name).filter(LessonCategory.id.in_(category_ids)).all()
        return {row[0]: row[1] for row in rows}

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

    # ── Admin: hàng chờ duyệt ───────────────────────────────────────────────
    @staticmethod
    def list_review_requests(
        db: Session,
        *,
        expert_name: str | None = None,
        expert_email: str | None = None,
        status: str | None = None,
        resource_type: str | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[tuple[ResourceUsage, LearningResource, User]], int]:
        query = (
            db.query(ResourceUsage, LearningResource, User)
            .join(LearningResource, LearningResource.id == ResourceUsage.resource_id)
            .join(User, User.id == LearningResource.expert_id)
            .filter(LearningResource.resource_type.in_(REVIEW_TYPES))
        )
        if expert_name:
            query = query.filter(User.full_name.ilike(f"%{expert_name}%"))
        if expert_email:
            query = query.filter(User.email.ilike(f"%{expert_email}%"))
        if status:
            query = query.filter(ResourceUsage.status == status)
        if resource_type:
            query = query.filter(LearningResource.resource_type == resource_type)
        total = query.count()
        pending_first = case((ResourceUsage.status == USAGE_PENDING, 0), else_=1)
        rows = (
            query.order_by(pending_first, ResourceUsage.submitted_at.desc(), ResourceUsage.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return rows, total

    @staticmethod
    def get_review_request(db: Session, usage_id: int, lock: bool = False):
        query = (
            db.query(ResourceUsage, LearningResource, User)
            .join(LearningResource, LearningResource.id == ResourceUsage.resource_id)
            .join(User, User.id == LearningResource.expert_id)
            .filter(ResourceUsage.id == usage_id, LearningResource.resource_type.in_(REVIEW_TYPES))
        )
        if lock:  # khóa dòng yêu cầu: hai Admin duyệt cùng lúc không ghi đè nhau
            query = query.with_for_update(of=ResourceUsage)
        return query.first()

    @staticmethod
    def count_pending_reviews(db: Session) -> int:
        return (
            db.query(func.count(ResourceUsage.id))
            .join(LearningResource, LearningResource.id == ResourceUsage.resource_id)
            .filter(ResourceUsage.status == USAGE_PENDING, LearningResource.resource_type.in_(REVIEW_TYPES))
            .scalar()
            or 0
        )

    @staticmethod
    def reviewer_names(db: Session, user_ids: set[int]) -> dict[int, str]:
        if not user_ids:
            return {}
        return dict(db.query(User.id, User.full_name).filter(User.id.in_(user_ids)).all())


learning_resource_repository = LearningResourceRepository()
