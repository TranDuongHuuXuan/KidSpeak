"""Thông báo cho giảng viên (bảng notifications, hiển thị ở chuông trên header Expert).

Các hàm chỉ `db.add(...)`, KHÔNG commit: thông báo được lưu cùng giao dịch của thao tác gây ra nó,
thao tác lỗi (rollback) thì thông báo cũng không được tạo.

Các sự kiện khác đã có thông báo sẵn ở nơi khác:
- Học viên mới tham gia lớp: student_expert_service
- Học viên lên cấp / hoàn thành lộ trình: learning_path_progress_service
"""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config.config import settings
from app.models.lesson import Lesson
from app.models.notification import Notification
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.student_teacher import StudentTeacher
from app.models.user import User

TYPE_LESSON_REVIEW = "lesson_review"
TYPE_RESOURCE_REVIEW = "resource_review"
TYPE_AUDIO_FAILED = "audio_failed"
TYPE_STUDENT_NEEDS_HELP = "student_needs_help"

# "Cần hỗ trợ": N lượt luyện gần nhất đều dưới ngưỡng "xong từ"; tối đa 1 thông báo / học viên / ngày.
LOW_SCORE_STREAK = 3
NEEDS_HELP_COOLDOWN = timedelta(hours=24)
MAX_WORDS_IN_MESSAGE = 5


def _add(db: Session, user_id: int | None, title: str, content: str, type_: str, url: str) -> None:
    if not user_id:
        return
    db.add(Notification(user_id=user_id, title=title[:255], content=content, type=type_, url=url))


def _lesson_url(lesson: Lesson) -> str:
    return f"/expert/lessons/{lesson.id}/vocabularies"


def _word_list(words: list[str]) -> str:
    shown = ", ".join(f"“{word}”" for word in words[:MAX_WORDS_IN_MESSAGE])
    rest = len(words) - MAX_WORDS_IN_MESSAGE
    return f"{shown} và {rest} từ khác" if rest > 0 else shown


# ── Admin duyệt nội dung ─────────────────────────────────────────────────────
def lesson_approved(db: Session, lesson: Lesson) -> None:
    _add(db, lesson.creator_id, "Bài học đã được duyệt",
         f"Bài học “{lesson.title}” đã được quản trị viên phê duyệt. Audio đang được tạo cho các từ vựng.",
         TYPE_LESSON_REVIEW, _lesson_url(lesson))


def lesson_rejected(db: Session, lesson: Lesson, reason: str) -> None:
    _add(db, lesson.creator_id, "Bài học bị từ chối",
         f"Bài học “{lesson.title}” bị từ chối. Lý do: {reason.strip() or 'không ghi rõ'}.",
         TYPE_LESSON_REVIEW, _lesson_url(lesson))


def vocabulary_rejected(db: Session, lesson: Lesson, word: str, reason: str) -> None:
    _add(db, lesson.creator_id, "Từ vựng bị từ chối",
         f"Từ “{word}” trong bài “{lesson.title}” bị từ chối. Lý do: {reason.strip() or 'không ghi rõ'}.",
         TYPE_LESSON_REVIEW, _lesson_url(lesson))


def resource_reviewed(db: Session, expert_id: int, resource_name: str, approved: bool, reason: str | None = None) -> None:
    if approved:
        title, content = "Học liệu đã được duyệt", f"Học liệu “{resource_name}” đã được duyệt và hiển thị cho học viên."
    else:
        title = "Học liệu bị từ chối"
        content = f"Học liệu “{resource_name}” bị từ chối. Lý do: {(reason or '').strip() or 'không ghi rõ'}."
    _add(db, expert_id, title, content, TYPE_RESOURCE_REVIEW, "/expert/resources")


# ── Tạo audio ────────────────────────────────────────────────────────────────
def audio_failed(db: Session, lesson: Lesson, failed_words: list[str]) -> bool:
    """Trả True nếu đã thêm thông báo (người gọi cần commit)."""
    creator_id = getattr(lesson, "creator_id", None)
    if not failed_words or not creator_id:
        return False
    _add(db, creator_id, "Tạo audio thất bại",
         f"{len(failed_words)} từ trong bài “{lesson.title}” chưa tạo được audio: {_word_list(failed_words)}. "
         "Bài học chỉ mở cho học viên khi mọi từ đã có audio.",
         TYPE_AUDIO_FAILED, _lesson_url(lesson))
    return True


# ── Học viên cần hỗ trợ ──────────────────────────────────────────────────────
def check_student_needs_help(db: Session, student: User, now: datetime | None = None) -> int:
    """Gọi sau khi lưu (flush) một lượt luyện. Trả về số thông báo đã tạo."""
    threshold = settings.word_completed_min_score
    recent = (
        db.query(PracticeDetail.overall_score)
        .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
        .filter(PracticeSession.user_id == student.id, PracticeDetail.overall_score.isnot(None))
        .order_by(PracticeDetail.created_at.desc(), PracticeDetail.id.desc())
        .limit(LOW_SCORE_STREAK)
        .all()
    )
    scores = [score for (score,) in recent]
    if len(scores) < LOW_SCORE_STREAK or any(score >= threshold for score in scores):
        return 0

    now = now or datetime.utcnow()
    url = f"/expert/students/{student.id}/learning-paths"
    created = 0
    teacher_ids = [tid for (tid,) in db.query(StudentTeacher.teacher_id).filter(StudentTeacher.student_id == student.id).all()]
    for teacher_id in teacher_ids:
        already = (
            db.query(Notification.id)
            .filter(
                Notification.user_id == teacher_id,
                Notification.type == TYPE_STUDENT_NEEDS_HELP,
                Notification.url == url,
                Notification.created_at > now - NEEDS_HELP_COOLDOWN,
            )
            .first()
        )
        if already:
            continue
        average = round(sum(scores) / len(scores))
        _add(db, teacher_id, f"{student.full_name} cần được hỗ trợ",
             f"{LOW_SCORE_STREAK} lượt luyện phát âm gần nhất đều dưới {int(threshold)} điểm (trung bình {average}).",
             TYPE_STUDENT_NEEDS_HELP, url)
        created += 1
    return created
