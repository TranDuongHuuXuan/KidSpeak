from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.comment import Comment
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.practice_suggestion import PracticeSuggestion
from app.models.review import Review
from app.models.vocabulary import Vocabulary


class LessonRepository:
    @staticmethod
    def list_categories(db: Session, skip: int, limit: int, condition=None):
        """condition: giới hạn phạm vi (ownership.visible_categories_condition); None = tất cả."""
        query = db.query(LessonCategory).options(joinedload(LessonCategory.expert))
        if condition is not None:
            query = query.filter(condition)
        total = query.count()
        items = (
            query.order_by(LessonCategory.order.asc(), LessonCategory.id.asc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    @staticmethod
    def get_category(db: Session, category_id: int):
        return (
            db.query(LessonCategory)
            .options(joinedload(LessonCategory.expert))
            .filter(LessonCategory.id == category_id)
            .first()
        )

    @staticmethod
    def count_category_lessons(db: Session, category_id: int) -> int:
        return (
            db.query(func.count(Lesson.id))
            .filter(Lesson.category_id == category_id)
            .scalar()
            or 0
        )

    @staticmethod
    def list_lessons(
        db: Session,
        *,
        skip: int,
        limit: int,
        category_id: int | None,
        level: str | None,
        is_published: bool | None,
        search: str | None,
        creator_id: int | None = None,
    ):
        query = db.query(Lesson).options(
            joinedload(Lesson.category),
            joinedload(Lesson.creator),
        )
        if creator_id is not None:
            query = query.filter(Lesson.creator_id == creator_id)
        if category_id is not None:
            query = query.filter(Lesson.category_id == category_id)
        if level is not None:
            query = query.filter(Lesson.level == level)
        if is_published is not None:
            query = query.filter(Lesson.is_published.is_(is_published))
        if search:
            query = query.filter(Lesson.title.ilike(f"%{search.strip()}%"))

        total = query.count()
        items = (
            query.order_by(Lesson.order.asc(), Lesson.id.asc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    @staticmethod
    def get_lesson(db: Session, lesson_id: int):
        return (
            db.query(Lesson)
            .options(joinedload(Lesson.category), joinedload(Lesson.creator))
            .filter(Lesson.id == lesson_id)
            .first()
        )

    @staticmethod
    def category_name_exists(
        db: Session, name: str, owner_id: int | None = None, exclude_id: int | None = None,
    ) -> bool:
        """Trùng tên trong phạm vi chủ sở hữu.

        owner_id None (danh mục dùng chung): so với các danh mục dùng chung.
        owner_id = Expert: so với danh mục của chính Expert đó VÀ danh mục dùng chung
        (tránh Expert thấy hai danh mục cùng tên trong danh sách chọn).
        """
        scope = (
            LessonCategory.expert_id.is_(None)
            if owner_id is None
            else or_(LessonCategory.expert_id.is_(None), LessonCategory.expert_id == owner_id)
        )
        query = db.query(LessonCategory.name).filter(scope)
        if exclude_id is not None:
            query = query.filter(LessonCategory.id != exclude_id)
        # So sánh bằng Python (casefold) để đúng với chữ có dấu trên mọi CSDL;
        # mỗi phạm vi chỉ có số ít danh mục. PostgreSQL còn có unique index lower(name).
        target = name.strip().casefold()
        return any((existing or "").strip().casefold() == target for (existing,) in query.all())

    @staticmethod
    def has_lesson_references(db: Session, lesson_id: int) -> bool:
        reference_queries = (
            db.query(Vocabulary.id).filter(Vocabulary.lesson_id == lesson_id),
            db.query(PracticeSuggestion.id).filter(PracticeSuggestion.lesson_id == lesson_id),
            db.query(Comment.id).filter(Comment.lesson_id == lesson_id),
            db.query(Review.id).filter(Review.lesson_id == lesson_id),
        )
        return any(query.first() is not None for query in reference_queries)

    @staticmethod
    def create_category(db: Session, category: LessonCategory) -> LessonCategory:
        db.add(category)
        db.commit()
        db.refresh(category)
        return category

    @staticmethod
    def save_category(db: Session, category: LessonCategory) -> LessonCategory:
        db.add(category)
        db.commit()
        db.refresh(category)
        return category

    @staticmethod
    def delete_category(db: Session, category: LessonCategory) -> None:
        db.delete(category)
        db.commit()

    @staticmethod
    def create_lesson(db: Session, lesson: Lesson) -> Lesson:
        db.add(lesson)
        db.commit()
        db.refresh(lesson)
        return lesson

    @staticmethod
    def save_lesson(db: Session, lesson: Lesson) -> Lesson:
        db.add(lesson)
        db.commit()
        db.refresh(lesson)
        return lesson

    @staticmethod
    def delete_lesson(db: Session, lesson: Lesson) -> None:
        db.delete(lesson)
        db.commit()

    # ------------------------------------------------------------------ #
    # Admin approval queries                                               #
    # ------------------------------------------------------------------ #

    @staticmethod
    def list_lessons_pending_approval(
        db: Session,
        skip: int,
        limit: int,
        status: str | None = "pending",
        email: str | None = None,
    ):
        """List lessons for admin moderation.

        status: pending | approved | rejected | None (tất cả)
        email:  lọc theo email Expert tạo bài (chứa, không phân biệt hoa thường)
        """
        from app.models.user import User

        query = db.query(Lesson).options(
            joinedload(Lesson.category), joinedload(Lesson.creator)
        )
        if status:
            query = query.filter(Lesson.approval_status == status)
        if email:
            query = query.join(User, Lesson.creator_id == User.id).filter(
                User.email.ilike(f"%{email.strip()}%")
            )
        total = query.count()
        order = Lesson.created_at.asc() if status == "pending" else Lesson.created_at.desc()
        # Bài đã duyệt có từ vựng mới/sửa đang chờ duyệt → đưa lên đầu danh sách.
        has_pending_vocab = (
            db.query(Vocabulary.id)
            .filter(
                Vocabulary.lesson_id == Lesson.id,
                Vocabulary.approval_status == "pending",
            )
            .exists()
        )
        needs_vocab_review = case(
            (and_(Lesson.approval_status == "approved", has_pending_vocab), 0),
            else_=1,
        )
        items = (
            query.order_by(needs_vocab_review, order)
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    @staticmethod
    def count_lessons_pending_approval(db: Session) -> int:
        return db.query(Lesson).filter(Lesson.approval_status == "pending").count()

    @staticmethod
    def get_lesson_with_vocab(db: Session, lesson_id: int):
        return (
            db.query(Lesson)
            .options(
                joinedload(Lesson.category),
                joinedload(Lesson.creator),
                joinedload(Lesson.vocabulary),
            )
            .filter(Lesson.id == lesson_id)
            .first()
        )

    @staticmethod
    def list_lessons_for_student(
        db: Session,
        skip: int,
        limit: int,
        category_id=None,
        level=None,
        search=None,
    ):
        query = (
            db.query(Lesson)
            .options(joinedload(Lesson.category), joinedload(Lesson.creator))
            .filter(Lesson.approval_status == "approved", Lesson.is_active.is_(True))
        )
        if category_id:
            query = query.filter(Lesson.category_id == category_id)
        if level:
            query = query.filter(Lesson.level == level)
        if search:
            query = query.filter(Lesson.title.ilike(f"%{search.strip()}%"))
        total = query.count()
        items = (
            query.order_by(Lesson.order.asc(), Lesson.id.asc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    @staticmethod
    def count_pending_vocabularies_by_lesson(db: Session, lesson_ids: list[int]) -> dict[int, int]:
        if not lesson_ids:
            return {}

        rows = (
            db.query(Vocabulary.lesson_id, func.count(Vocabulary.id))
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .filter(
                Vocabulary.lesson_id.in_(lesson_ids),
                Vocabulary.approval_status == "pending",
                Lesson.approval_status == "approved",
            )
            .group_by(Vocabulary.lesson_id)
            .all()
        )
        return {lesson_id: count for lesson_id, count in rows}

    @staticmethod
    def count_lessons_with_pending_vocabularies(db: Session) -> int:
        return (
            db.query(func.count(func.distinct(Vocabulary.lesson_id)))
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .filter(
                Vocabulary.approval_status == "pending",
                Lesson.approval_status == "approved",
            )
            .scalar()
            or 0
        )
