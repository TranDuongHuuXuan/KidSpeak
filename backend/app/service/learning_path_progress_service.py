"""Lõi tính tiến độ lộ trình học tập (bước 2).

Luồng "domino" sau mỗi lần luyện một từ:

    practice_details được lưu
        → (1) tính lại student_topic_progress của bài học (lesson) chứa từ đó
        → (2) tính lại progress / current_topic_id của mọi lộ trình của học sinh có chứa bài học đó
        → (3) lộ trình chuẩn đủ 100% và điểm TB ≥ ngưỡng: COMPLETED + mở cấp kế tiếp + thông báo

Mọi giá trị đều được TÍNH LẠI từ dữ liệu gốc (practice_details), không cộng dồn, nên gọi
lặp lại nhiều lần vẫn cho cùng kết quả và tự đúng khi giảng viên sửa danh sách bài học.

Các hàm ở đây chỉ flush, KHÔNG commit — người gọi (API) commit cùng transaction của mình.
"""
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config.config import settings
from app.models.learning_path import (
    LEVELS,
    PATH_ACTIVE,
    PATH_TYPE_STANDARD,
    LearningPath,
)
from app.models.learning_path_topic import LearningPathTopic
from app.models.notification import Notification
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.student_learning_path import (
    SLP_ARCHIVED,
    SLP_COMPLETED,
    SLP_IN_PROGRESS,
    SLP_NOT_STARTED,
    SLP_SKIPPED,
    StudentLearningPath,
)
from app.models.student_topic_progress import (
    TOPIC_COMPLETED,
    TOPIC_IN_PROGRESS,
    TOPIC_NOT_STARTED,
    StudentTopicProgress,
)
from app.models.vocabulary import Vocabulary

# Lộ trình ở các trạng thái này không còn được tính lại (đã xong / bỏ qua / lưu trữ).
FROZEN_ENROLLMENT_STATUSES = (SLP_COMPLETED, SLP_SKIPPED, SLP_ARCHIVED)

LEVEL_LABELS = {"BASIC": "Cơ bản", "INTERMEDIATE": "Trung cấp", "ADVANCED": "Nâng cao"}

NOTIFY_TYPE = "learning_path"


def next_level(level: str | None) -> str | None:
    if level not in LEVELS:
        return None
    index = LEVELS.index(level)
    return LEVELS[index + 1] if index + 1 < len(LEVELS) else None


def ensure_standard_paths(db: Session, expert_id: int) -> list[LearningPath]:
    """Bảo đảm Expert có đủ 3 lộ trình chuẩn (BASIC / INTERMEDIATE / ADVANCED). Idempotent."""
    existing = {
        path.level: path
        for path in db.query(LearningPath).filter(
            LearningPath.expert_id == expert_id,
            LearningPath.path_type == PATH_TYPE_STANDARD,
        )
    }
    for level in LEVELS:
        if level not in existing:
            path = LearningPath(
                expert_id=expert_id,
                path_type=PATH_TYPE_STANDARD,
                level=level,
                title=f"Lộ trình {LEVEL_LABELS[level]}",
                status=PATH_ACTIVE,
            )
            db.add(path)
            existing[level] = path
    db.flush()
    return [existing[level] for level in LEVELS]


class LearningPathProgressService:
    # ── (1) Tiến độ một bài học ──────────────────────────────────────────────
    @staticmethod
    def update_topic_progress(db: Session, student_id: int, lesson_id: int) -> StudentTopicProgress:
        """Tính lại tiến độ của học sinh trên một bài học từ practice_details.

        - total_words: số từ đã được duyệt của bài học.
        - completed_words: số từ có điểm CAO NHẤT ≥ WORD_COMPLETED_MIN_SCORE.
        - avg_score: trung bình điểm cao nhất của các từ đã luyện (None nếu chưa luyện từ nào).
        """
        approved_vocab = (
            db.query(Vocabulary.id)
            .filter(Vocabulary.lesson_id == lesson_id, Vocabulary.approval_status == "approved")
            .subquery()
        )
        total_words = db.query(func.count()).select_from(approved_vocab).scalar() or 0

        best_scores = [
            score
            for (score,) in (
                db.query(func.max(PracticeDetail.overall_score))
                .join(PracticeSession, PracticeSession.id == PracticeDetail.session_id)
                .filter(
                    PracticeSession.user_id == student_id,
                    PracticeDetail.vocabulary_id.in_(db.query(approved_vocab.c.id)),
                    PracticeDetail.overall_score.isnot(None),
                )
                .group_by(PracticeDetail.vocabulary_id)
                .all()
            )
        ]
        completed_words = sum(1 for score in best_scores if score >= settings.word_completed_min_score)
        avg_score = round(sum(best_scores) / len(best_scores), 2) if best_scores else None

        if total_words > 0 and completed_words >= total_words:
            status = TOPIC_COMPLETED
        elif best_scores:
            status = TOPIC_IN_PROGRESS
        else:
            status = TOPIC_NOT_STARTED

        row = (
            db.query(StudentTopicProgress)
            .filter(StudentTopicProgress.student_id == student_id, StudentTopicProgress.lesson_id == lesson_id)
            .first()
        )
        if row is None:
            row = StudentTopicProgress(student_id=student_id, lesson_id=lesson_id)
            db.add(row)
        row.total_words = total_words
        row.completed_words = min(completed_words, total_words)
        row.avg_score = avg_score
        if status == TOPIC_COMPLETED and row.status != TOPIC_COMPLETED:
            row.completed_at = datetime.utcnow()
        elif status != TOPIC_COMPLETED:
            row.completed_at = None
        row.status = status
        row.updated_at = datetime.utcnow()
        db.flush()
        return row

    # ── Điểm vào chính: gọi sau mỗi lần lưu practice_details ─────────────────
    def on_practice_saved(self, db: Session, student_id: int, vocabulary_id: int) -> None:
        """Gọi ngay sau khi lưu (flush) một practice_details của học sinh.

        Tính lại bài học chứa từ vừa luyện, rồi mọi lộ trình của học sinh chứa bài học đó.
        Lộ trình được tính lại MỖI lần (không chỉ khi bài vừa hoàn thành) vì điểm trung bình
        thay đổi theo từng lần luyện: lộ trình đã 100% nhưng điểm TB < 70 sẽ được lên cấp
        ngay khi học sinh luyện lại và kéo điểm TB vượt ngưỡng.
        """
        lesson_id = db.query(Vocabulary.lesson_id).filter(Vocabulary.id == vocabulary_id).scalar()
        if lesson_id is None:
            return
        self.update_topic_progress(db, student_id, lesson_id)

        enrollments = (
            db.query(StudentLearningPath)
            .join(LearningPathTopic, LearningPathTopic.path_id == StudentLearningPath.path_id)
            .filter(
                StudentLearningPath.student_id == student_id,
                LearningPathTopic.lesson_id == lesson_id,
                StudentLearningPath.status.notin_(FROZEN_ENROLLMENT_STATUSES),
            )
            .all()
        )
        for enrollment in enrollments:
            self.recalculate_enrollment(db, enrollment)

    # ── (2) Tiến độ một lộ trình của một học sinh ────────────────────────────
    def _topic_rows(self, db: Session, student_id: int, lesson_ids: list[int]) -> dict[int, StudentTopicProgress]:
        """Tiến độ các bài học; bài chưa có dòng thì tính ngay (học sinh có thể đã luyện trước đó)."""
        if not lesson_ids:
            return {}
        rows = {
            row.lesson_id: row
            for row in db.query(StudentTopicProgress).filter(
                StudentTopicProgress.student_id == student_id,
                StudentTopicProgress.lesson_id.in_(lesson_ids),
            )
        }
        for lesson_id in lesson_ids:
            if lesson_id not in rows:
                rows[lesson_id] = self.update_topic_progress(db, student_id, lesson_id)
        return rows

    def recalculate_enrollment(self, db: Session, enrollment: StudentLearningPath) -> None:
        """Tính lại progress, current_topic_id, status của một học sinh trên một lộ trình.

        progress = số bài CHÍNH đã COMPLETED / tổng số bài chính × 100 (bài mở rộng không tính).
        current_topic = bài chính đầu tiên (theo order) chưa hoàn thành — các bài sau nó còn khóa.
        """
        if enrollment.status in FROZEN_ENROLLMENT_STATUSES:
            return
        path = enrollment.path or db.get(LearningPath, enrollment.path_id)
        main_topics = sorted(
            (topic for topic in path.topics if not topic.is_optional),
            key=lambda topic: (topic.order, topic.id),
        )
        rows = self._topic_rows(db, enrollment.student_id, [topic.lesson_id for topic in main_topics])

        completed = [t for t in main_topics if rows[t.lesson_id].status == TOPIC_COMPLETED]
        total = len(main_topics)
        enrollment.progress = round(len(completed) / total * 100, 2) if total else 0.0
        enrollment.current_topic_id = next(
            (t.id for t in main_topics if rows[t.lesson_id].status != TOPIC_COMPLETED),
            None,
        )
        started = any(rows[t.lesson_id].status != TOPIC_NOT_STARTED for t in main_topics)
        if started and enrollment.status == SLP_NOT_STARTED:
            enrollment.status = SLP_IN_PROGRESS
            enrollment.started_at = enrollment.started_at or datetime.utcnow()
        elif not started and enrollment.status == SLP_IN_PROGRESS:
            enrollment.status = SLP_NOT_STARTED  # ví dụ: giảng viên thay toàn bộ bài học
        enrollment.updated_at = datetime.utcnow()
        db.flush()

        # Lộ trình rỗng (chưa có bài chính) không bao giờ được coi là hoàn thành.
        if total and len(completed) == total:
            self._complete_if_eligible(db, enrollment, path, main_topics, rows)

    @staticmethod
    def path_avg_score(main_topics, rows) -> float | None:
        scores = [rows[t.lesson_id].avg_score for t in main_topics if rows[t.lesson_id].avg_score is not None]
        return round(sum(scores) / len(scores), 2) if scores else None

    # ── (3) Hoàn thành + lên cấp ─────────────────────────────────────────────
    def _complete_if_eligible(self, db, enrollment, path, main_topics, rows) -> None:
        avg = self.path_avg_score(main_topics, rows)
        is_standard = path.path_type == PATH_TYPE_STANDARD
        # Lộ trình chuẩn cần điểm TB ≥ ngưỡng mới lên cấp; lộ trình cá nhân xong 100% là đủ.
        if is_standard and (avg is None or avg < settings.level_up_min_avg_score):
            return

        enrollment.status = SLP_COMPLETED
        enrollment.progress = 100.0
        enrollment.current_topic_id = None
        enrollment.completed_at = datetime.utcnow()
        db.flush()

        student_name = enrollment.student.full_name if enrollment.student else "Học viên"
        if not is_standard:
            self._notify(db, enrollment.student_id, "Bạn đã hoàn thành lộ trình riêng",
                         f"Chúc mừng! Bạn đã hoàn thành lộ trình \"{path.title}\".",
                         "/student/learning-paths")
            self._notify(db, enrollment.expert_id, "Học viên hoàn thành lộ trình riêng",
                         f"{student_name} đã hoàn thành lộ trình \"{path.title}\" (điểm TB {avg}).",
                         f"/expert/students/{enrollment.student_id}/learning-paths")
            return

        done_label = LEVEL_LABELS.get(path.level, path.level)
        upcoming = next_level(path.level)
        if upcoming is None:
            self._notify(db, enrollment.student_id, "Bạn đã hoàn thành cấp cao nhất",
                         f"Chúc mừng! Bạn đã hoàn thành cấp {done_label} — cấp cao nhất của lộ trình.",
                         "/student/learning-paths")
            self._notify(db, enrollment.expert_id, "Học viên hoàn thành cấp cao nhất",
                         f"{student_name} đã hoàn thành cấp {done_label} (điểm TB {avg}).",
                         f"/expert/students/{enrollment.student_id}/learning-paths")
            return

        next_enrollment = self.open_level(db, enrollment.student_id, enrollment.expert_id, upcoming)
        next_label = LEVEL_LABELS[upcoming]
        self._notify(db, enrollment.student_id, f"Chúc mừng bạn lên cấp {next_label}!",
                     f"Bạn đã hoàn thành cấp {done_label} với điểm TB {avg}. Cấp {next_label} đã được mở.",
                     "/student/learning-paths")
        self._notify(db, enrollment.expert_id, "Học viên đã lên cấp",
                     f"{student_name} đã hoàn thành cấp {done_label} (điểm TB {avg}) "
                     f"và được chuyển lên cấp {next_label}.",
                     f"/expert/students/{enrollment.student_id}/learning-paths")
        # Học sinh có thể đã xong sẵn các bài của cấp mới (bài dùng chung giữa các cấp).
        self.recalculate_enrollment(db, next_enrollment)

    @staticmethod
    def open_level(db: Session, student_id: int, expert_id: int, level: str) -> StudentLearningPath:
        """Mở (tạo bản ghi) lộ trình chuẩn của một cấp cho học sinh.

        Cấp chưa có bài học nào vẫn được mở; giao diện dựa vào has_topics = False để hiển thị
        "Cô đang chuẩn bị nội dung", và khi giảng viên thêm bài thì tiến độ được tính lại.
        """
        path = next(p for p in ensure_standard_paths(db, expert_id) if p.level == level)
        enrollment = (
            db.query(StudentLearningPath)
            .filter(StudentLearningPath.student_id == student_id, StudentLearningPath.path_id == path.id)
            .first()
        )
        if enrollment is None:
            enrollment = StudentLearningPath(student_id=student_id, path_id=path.id, expert_id=expert_id)
            db.add(enrollment)
        if enrollment.status in (SLP_ARCHIVED, SLP_SKIPPED) or enrollment.status is None:
            enrollment.status = SLP_NOT_STARTED
            enrollment.progress = 0.0
            enrollment.completed_at = None
        db.flush()
        return enrollment

    @staticmethod
    def _notify(db: Session, user_id: int, title: str, content: str, url: str) -> None:
        db.add(Notification(user_id=user_id, title=title, content=content, type=NOTIFY_TYPE, url=url))

    # ── (4) Giảng viên sửa danh sách bài học ─────────────────────────────────
    def recalculate_path_for_all_students(self, db: Session, path_id: int) -> int:
        """Tính lại tiến độ mọi học sinh đang học lộ trình. Trả về số bản ghi đã tính lại."""
        enrollments = (
            db.query(StudentLearningPath)
            .filter(
                StudentLearningPath.path_id == path_id,
                StudentLearningPath.status.notin_(FROZEN_ENROLLMENT_STATUSES),
            )
            .all()
        )
        for enrollment in enrollments:
            self.recalculate_enrollment(db, enrollment)
        return len(enrollments)


learning_path_progress_service = LearningPathProgressService()
