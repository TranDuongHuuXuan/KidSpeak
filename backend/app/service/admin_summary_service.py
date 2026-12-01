"""Admin summary service — số liệu tổng hợp cho trang "Tổng hợp" của Admin.

Chỉ đọc dữ liệu, không ghi. Thời gian trả về dạng ISO 8601 UTC (có hậu tố "Z");
Frontend tự đổi sang giờ Việt Nam.

"Hoạt động gần đây" được dựng từ các mốc thời gian đã lưu trong DB (bảng
activity_logs hiện chưa được ghi):
  - lessons.created_at          → tạo bài học
  - lessons.approved_at         → duyệt bài học
  - vocabularies.created_at     → tạo từ vựng
  - vocabularies.audio_generated_at → tạo audio
Bảng vocabularies chưa có updated_at nên chưa thể hiện thao tác "sửa từ".
"""
from datetime import datetime

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.lesson import Lesson
from app.models.vocabulary import Vocabulary

APPROVAL_STATUSES = ("pending", "approved", "rejected")
ATTENTION_AUDIO_STATUSES = ("failed", "pending")
DEFAULT_ATTENTION_LIMIT = 20
DEFAULT_ACTIVITY_LIMIT = 15


def _iso_utc(value: datetime | None) -> str | None:
    """DB lưu datetime.utcnow() (naive) → ISO kèm "Z" để Frontend hiểu là UTC."""
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.isoformat()
    return value.isoformat(timespec="seconds") + "Z"


class AdminSummaryService:
    # ── Thống kê ──────────────────────────────────────────────────────────────

    @staticmethod
    def _count_by_approval(db: Session, model) -> dict[str, int]:
        rows = (
            db.query(model.approval_status, func.count(model.id))
            .group_by(model.approval_status)
            .all()
        )
        counts = {status: 0 for status in APPROVAL_STATUSES}
        for status, total in rows:
            counts[status or "pending"] = counts.get(status or "pending", 0) + total
        return counts

    def stats(self, db: Session) -> dict:
        lesson_counts = self._count_by_approval(db, Lesson)
        vocab_counts = self._count_by_approval(db, Vocabulary)
        failed_audio = (
            db.query(func.count(Vocabulary.id))
            .filter(Vocabulary.audio_status == "failed")
            .scalar()
        )
        return {
            "total_lessons": sum(lesson_counts.values()),
            "total_vocabularies": sum(vocab_counts.values()),
            "pending_lessons": lesson_counts["pending"],
            "pending_vocabularies": vocab_counts["pending"],
            "failed_audio_vocabularies": failed_audio or 0,
            "lesson_approval": lesson_counts,
            "vocabulary_approval": vocab_counts,
        }

    # ── Kiểm duyệt ────────────────────────────────────────────────────────────

    def approved_lessons_with_pending_vocab(self, db: Session) -> list[dict]:
        """Bài đã duyệt nhưng còn từ vựng chờ duyệt → nhãn "Cần duyệt từ vựng"."""
        rows = (
            db.query(Lesson.id, Lesson.title, func.count(Vocabulary.id))
            .join(Vocabulary, Vocabulary.lesson_id == Lesson.id)
            .filter(
                Lesson.approval_status == "approved",
                Vocabulary.approval_status == "pending",
            )
            .group_by(Lesson.id, Lesson.title)
            .order_by(func.count(Vocabulary.id).desc(), Lesson.id.desc())
            .all()
        )
        return [
            {"lesson_id": lesson_id, "title": title, "pending_vocabulary_count": total}
            for lesson_id, title, total in rows
        ]

    # ── Cần xử lý ─────────────────────────────────────────────────────────────

    def attention_vocabularies(self, db: Session, limit: int) -> tuple[list[dict], int]:
        """Từ có audio đánh vần hoặc đọc thường đang failed / pending.

        Từ lỗi (failed) xếp trước, sau đó tới từ mới nhất.
        """
        condition = or_(
            Vocabulary.spelling_audio_status.in_(ATTENTION_AUDIO_STATUSES),
            Vocabulary.normal_audio_status.in_(ATTENTION_AUDIO_STATUSES),
        )
        total = db.query(func.count(Vocabulary.id)).filter(condition).scalar() or 0
        has_failed = or_(
            Vocabulary.spelling_audio_status == "failed",
            Vocabulary.normal_audio_status == "failed",
        )
        rows = (
            db.query(Vocabulary, Lesson)
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .filter(condition)
            .order_by(has_failed.desc(), Vocabulary.created_at.desc(), Vocabulary.id.desc())
            .limit(limit)
            .all()
        )
        items = [
            {
                "id": vocab.id,
                "word": vocab.word,
                "lesson_id": lesson.id,
                "lesson_title": lesson.title,
                "lesson_approval_status": lesson.approval_status,
                "approval_status": vocab.approval_status or "pending",
                "audio_status": vocab.audio_status,
                "spelling_audio_status": vocab.spelling_audio_status,
                "normal_audio_status": vocab.normal_audio_status,
                "audio_error": vocab.audio_error,
                "created_at": _iso_utc(vocab.created_at),
            }
            for vocab, lesson in rows
        ]
        return items, total

    # ── Hoạt động gần đây ─────────────────────────────────────────────────────

    def recent_activities(self, db: Session, limit: int) -> list[dict]:
        activities: list[dict] = []

        for lesson in (
            db.query(Lesson).order_by(Lesson.created_at.desc()).limit(limit).all()
        ):
            activities.append({
                "id": f"lesson-created-{lesson.id}",
                "type": "lesson_created",
                "title": f"Tạo bài học “{lesson.title}”",
                "lesson_id": lesson.id,
                "lesson_title": lesson.title,
                "at": lesson.created_at,
            })

        for lesson in (
            db.query(Lesson)
            .filter(Lesson.approved_at.isnot(None))
            .order_by(Lesson.approved_at.desc())
            .limit(limit)
            .all()
        ):
            activities.append({
                "id": f"lesson-approved-{lesson.id}",
                "type": "lesson_approved",
                "title": f"Duyệt bài học “{lesson.title}”",
                "lesson_id": lesson.id,
                "lesson_title": lesson.title,
                "at": lesson.approved_at,
            })

        for vocab, lesson in (
            db.query(Vocabulary, Lesson)
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .order_by(Vocabulary.created_at.desc())
            .limit(limit)
            .all()
        ):
            activities.append({
                "id": f"vocab-created-{vocab.id}",
                "type": "vocabulary_created",
                "title": f"Tạo từ vựng “{vocab.word}”",
                "lesson_id": lesson.id,
                "lesson_title": lesson.title,
                "at": vocab.created_at,
            })

        for vocab, lesson in (
            db.query(Vocabulary, Lesson)
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .filter(Vocabulary.audio_generated_at.isnot(None))
            .order_by(Vocabulary.audio_generated_at.desc())
            .limit(limit)
            .all()
        ):
            activities.append({
                "id": f"vocab-audio-{vocab.id}",
                "type": "audio_generated",
                "title": f"Tạo audio cho từ “{vocab.word}”",
                "lesson_id": lesson.id,
                "lesson_title": lesson.title,
                "status": vocab.audio_status,
                "at": vocab.audio_generated_at,
            })

        activities = [item for item in activities if item["at"] is not None]
        activities.sort(key=lambda item: item["at"], reverse=True)
        for item in activities:
            item["at"] = _iso_utc(item["at"])
        return activities[:limit]

    # ── Gộp ───────────────────────────────────────────────────────────────────

    def summary(
        self,
        db: Session,
        attention_limit: int = DEFAULT_ATTENTION_LIMIT,
        activity_limit: int = DEFAULT_ACTIVITY_LIMIT,
    ) -> dict:
        attention, attention_total = self.attention_vocabularies(db, attention_limit)
        return {
            "stats": self.stats(db),
            "moderation": {
                "approved_with_pending_vocabularies": self.approved_lessons_with_pending_vocab(db),
            },
            "attention": {"items": attention, "total": attention_total},
            "activities": self.recent_activities(db, activity_limit),
            "generated_at": _iso_utc(datetime.utcnow()),
        }


admin_summary_service = AdminSummaryService()
