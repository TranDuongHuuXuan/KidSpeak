"""Bài học (chủ đề) của học viên kèm tiến độ và lịch sử luyện — dùng cho trang Chủ đề,
Chi tiết chủ đề và Kết quả học tập.

Phạm vi: mọi bài đã duyệt + đang hoạt động (giống GET /student/lessons). Chỉ từ vựng đã
duyệt mới được tính, khớp với cách lộ trình tính tiến độ (learning_path_progress_service).

Tiến độ được TÍNH TỪ practice_details mỗi lần gọi (không đọc student_topic_progress) để
luôn khớp khi giảng viên thêm / bớt từ; riêng thời điểm hoàn thành lấy từ
student_topic_progress.completed_at nếu có.
"""
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config.config import settings
from app.models.lesson import Lesson
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.student_topic_progress import (
    TOPIC_COMPLETED,
    TOPIC_IN_PROGRESS,
    TOPIC_NOT_STARTED,
    StudentTopicProgress,
)
from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.service.lesson_service import lesson_service
from app.service.spelling_clip_service import spelling_clip_service


class StudentLessonNotFoundError(Exception):
    status_code = 404
    message = "Không tìm thấy bài học hoặc bài học chưa được mở."


def _active_lesson_condition():
    return (Lesson.approval_status == "approved") & Lesson.is_active.is_(True)


def _status(total: int, completed: int, practiced: int) -> str:
    if total > 0 and completed >= total:
        return TOPIC_COMPLETED
    return TOPIC_IN_PROGRESS if practiced else TOPIC_NOT_STARTED


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


class StudentLessonProgressService:
    # ── Truy vấn dùng chung ──────────────────────────────────────────────────
    @staticmethod
    def _word_stats(db: Session, student_id: int, lesson_ids: list[int] | None = None) -> dict[int, dict]:
        """vocabulary_id → {lesson_id, attempts, best, last_at} cho các từ đã duyệt học viên đã luyện."""
        query = (
            db.query(
                PracticeDetail.vocabulary_id,
                Vocabulary.lesson_id,
                func.count(PracticeDetail.id),
                func.max(PracticeDetail.overall_score),
                func.max(PracticeDetail.created_at),
            )
            .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
            .join(Vocabulary, Vocabulary.id == PracticeDetail.vocabulary_id)
            .filter(PracticeSession.user_id == student_id, Vocabulary.approval_status == "approved")
            .group_by(PracticeDetail.vocabulary_id, Vocabulary.lesson_id)
        )
        if lesson_ids is not None:
            query = query.filter(Vocabulary.lesson_id.in_(lesson_ids))
        return {
            vocab_id: {"lesson_id": lesson_id, "attempts": attempts, "best": best, "last_at": last_at}
            for vocab_id, lesson_id, attempts, best, last_at in query.all()
        }

    @staticmethod
    def _completed_at(db: Session, student_id: int, lesson_ids: list[int]) -> dict[int, datetime]:
        if not lesson_ids:
            return {}
        return {
            lesson_id: completed_at
            for lesson_id, completed_at in db.query(StudentTopicProgress.lesson_id, StudentTopicProgress.completed_at)
            .filter(
                StudentTopicProgress.student_id == student_id,
                StudentTopicProgress.lesson_id.in_(lesson_ids),
                StudentTopicProgress.status == TOPIC_COMPLETED,
            )
        }

    @staticmethod
    def _progress_row(lesson_id: int, total: int, stats: list[dict], completed_at: datetime | None) -> dict:
        scored = [s["best"] for s in stats if s["best"] is not None]
        completed = sum(1 for score in scored if score >= settings.word_completed_min_score)
        completed = min(completed, total)
        status = _status(total, completed, len(stats))
        return {
            "lesson_id": lesson_id,
            "word_count": total,
            "practiced_words": len(stats),
            "completed_words": completed,
            "progress": round(completed / total * 100) if total else 0,
            "avg_score": round(sum(scored) / len(scored), 1) if scored else None,
            "status": status,
            "attempts": sum(s["attempts"] for s in stats),
            "last_practiced_at": _iso(max((s["last_at"] for s in stats if s["last_at"]), default=None)),
            "completed_at": _iso(completed_at) if status == TOPIC_COMPLETED else None,
        }

    # ── API ──────────────────────────────────────────────────────────────────
    def progress_overview(self, db: Session, student: User) -> list[dict]:
        """Tiến độ của học viên trên MỌI bài đang mở (kể cả bài chưa học — để có số từ)."""
        word_counts = dict(
            db.query(Lesson.id, func.count(Vocabulary.id))
            .outerjoin(
                Vocabulary,
                (Vocabulary.lesson_id == Lesson.id) & (Vocabulary.approval_status == "approved"),
            )
            .filter(_active_lesson_condition())
            .group_by(Lesson.id)
            .all()
        )
        lesson_ids = list(word_counts)
        by_lesson: dict[int, list[dict]] = {}
        for stats in self._word_stats(db, student.id, lesson_ids).values():
            by_lesson.setdefault(stats["lesson_id"], []).append(stats)
        completed_at = self._completed_at(db, student.id, lesson_ids)
        return [
            self._progress_row(lesson_id, word_counts[lesson_id], by_lesson.get(lesson_id, []), completed_at.get(lesson_id))
            for lesson_id in sorted(lesson_ids)
        ]

    def lesson_detail(self, db: Session, student: User, lesson_id: int) -> dict:
        """Một bài đang mở + từ vựng đã duyệt (kèm audio) + thống kê luyện của học viên trên từng từ."""
        lesson = (
            db.query(Lesson)
            .options(joinedload(Lesson.category), joinedload(Lesson.creator))
            .filter(Lesson.id == lesson_id, _active_lesson_condition())
            .first()
        )
        if lesson is None:
            raise StudentLessonNotFoundError()

        vocabularies = (
            db.query(Vocabulary)
            .filter(Vocabulary.lesson_id == lesson.id, Vocabulary.approval_status == "approved")
            .order_by(Vocabulary.order.asc(), Vocabulary.id.asc())
            .all()
        )
        stats = self._word_stats(db, student.id, [lesson.id])
        last_scores = self._last_scores(db, student.id, [v.id for v in vocabularies])

        words = []
        for vocab in vocabularies:
            stat = stats.get(vocab.id)
            best = stat["best"] if stat else None
            words.append({
                **lesson_service._vocab_data(vocab),
                "attempts": stat["attempts"] if stat else 0,
                "best_score": round(best, 1) if best is not None else None,
                "last_score": last_scores.get(vocab.id),
                "last_practiced_at": _iso(stat["last_at"]) if stat else None,
                "completed": best is not None and best >= settings.word_completed_min_score,
            })

        # Audio từng khối ghép tiếng lấy từ kho âm dùng chung (một truy vấn cho cả bài).
        spelling_clip_service.attach_urls(db, [word["syllables"] for word in words])

        progress = self._progress_row(
            lesson.id, len(vocabularies), list(stats.values()),
            self._completed_at(db, student.id, [lesson.id]).get(lesson.id),
        )
        return {**lesson_service._lesson_data(lesson), "progress": progress, "vocabularies": words}

    @staticmethod
    def _last_scores(db: Session, student_id: int, vocab_ids: list[int]) -> dict[int, float | None]:
        """Điểm của lượt luyện MỚI NHẤT trên từng từ."""
        if not vocab_ids:
            return {}
        rows = (
            db.query(PracticeDetail.vocabulary_id, PracticeDetail.overall_score)
            .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
            .filter(PracticeSession.user_id == student_id, PracticeDetail.vocabulary_id.in_(vocab_ids))
            .order_by(PracticeDetail.created_at.asc(), PracticeDetail.id.asc())
            .all()
        )
        latest: dict[int, float | None] = {}
        for vocab_id, score in rows:  # tăng dần theo thời gian → giá trị cuối là mới nhất
            latest[vocab_id] = round(score, 1) if score is not None else None
        return latest

    def practice_history(self, db: Session, student: User, limit: int = 500) -> list[dict]:
        """Các lượt luyện (có điểm) gần nhất của học viên, mới nhất trước, kèm điểm thành phần."""
        rows = (
            db.query(PracticeDetail, Vocabulary, Lesson)
            .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
            .join(Vocabulary, Vocabulary.id == PracticeDetail.vocabulary_id)
            .join(Lesson, Lesson.id == Vocabulary.lesson_id)
            .filter(
                PracticeSession.user_id == student.id,
                PracticeDetail.overall_score.isnot(None),
                Vocabulary.approval_status == "approved",
                _active_lesson_condition(),
            )
            .order_by(PracticeDetail.created_at.desc(), PracticeDetail.id.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": detail.id,
                "lesson_id": lesson.id,
                "lesson_title": lesson.title,
                "lesson_level": lesson.level,
                "vocabulary_id": vocab.id,
                "word": vocab.word,
                "pronunciation": vocab.pronunciation,
                "image_url": lesson_service.vocab_image_url(vocab),
                "score": round(detail.overall_score, 1),
                "initial_score": detail.initial_consonant_score,
                "final_score": detail.final_consonant_score,
                "tone_score": detail.tone_score,
                "transcription": detail.ai_transcription,
                "practiced_at": detail.created_at.isoformat(),
            }
            for detail, vocab, lesson in rows
        ]


student_lesson_progress_service = StudentLessonProgressService()
