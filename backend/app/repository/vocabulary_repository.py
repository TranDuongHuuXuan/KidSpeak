from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.vocabulary import Vocabulary


class VocabularyRepository:
    @staticmethod
    def list_by_lesson(
        db: Session,
        lesson_id: int,
        *,
        skip: int = 0,
        limit: int = 50,
        search: str | None = None,
        audio_status: str | None = None,
        approval_status: str | None = None,
    ) -> tuple[list[Vocabulary], int]:
        query = db.query(Vocabulary).filter(Vocabulary.lesson_id == lesson_id)
        if search:
            query = query.filter(Vocabulary.word.ilike(f"%{search.strip()}%"))
        if audio_status:
            query = query.filter(Vocabulary.audio_status == audio_status)
        if approval_status:
            query = query.filter(Vocabulary.approval_status == approval_status)
        total = query.count()
        items = (
            query.order_by(Vocabulary.order.asc(), Vocabulary.id.asc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return items, total

    @staticmethod
    def list_by_lesson_all(db: Session, lesson_id: int) -> list[Vocabulary]:
        """Return all vocabularies for a lesson without pagination (used by TTS)."""
        return (
            db.query(Vocabulary)
            .filter(Vocabulary.lesson_id == lesson_id)
            .order_by(Vocabulary.order.asc(), Vocabulary.id.asc())
            .all()
        )

    @staticmethod
    def get(db: Session, vocab_id: int) -> Vocabulary | None:
        return db.query(Vocabulary).filter(Vocabulary.id == vocab_id).first()

    @staticmethod
    def count_by_lesson(db: Session, lesson_id: int) -> int:
        return (
            db.query(func.count(Vocabulary.id))
            .filter(Vocabulary.lesson_id == lesson_id)
            .scalar()
            or 0
        )

    @staticmethod
    def word_exists(
        db: Session,
        lesson_id: int,
        word: str,
        exclude_id: int | None = None,
    ) -> bool:
        """Kiểm tra từ vựng đã tồn tại trong bài học (không phân biệt hoa thường)."""
        query = db.query(Vocabulary.id).filter(
            Vocabulary.lesson_id == lesson_id,
            func.lower(Vocabulary.word) == word.strip().lower(),
        )
        if exclude_id is not None:
            query = query.filter(Vocabulary.id != exclude_id)
        return db.query(query.exists()).scalar()

    @staticmethod
    def create(db: Session, vocab: Vocabulary) -> Vocabulary:
        db.add(vocab)
        db.commit()
        db.refresh(vocab)
        return vocab

    @staticmethod
    def save(db: Session, vocab: Vocabulary) -> Vocabulary:
        db.add(vocab)
        db.commit()
        db.refresh(vocab)
        return vocab

    @staticmethod
    def delete(db: Session, vocab: Vocabulary) -> None:
        db.delete(vocab)
        db.commit()
