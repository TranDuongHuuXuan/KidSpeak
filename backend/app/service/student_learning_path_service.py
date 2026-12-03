"""Lộ trình học tập phía học viên (bước 4).

Quy tắc truy cập (kiểm tra ở backend, không tin giao diện):
- Cấp độ chuẩn chỉ mở khi học viên có bản ghi student_learning_paths cho cấp đó (cấp đầu vào do
  giảng viên gán, hoặc cấp được mở khi lên cấp). Chưa có bản ghi = cấp đang khóa.
- Lộ trình riêng chỉ hiện khi giảng viên đã chuyển sang ACTIVE (DRAFT là bản nháp).
- Bản ghi ARCHIVED (giảng viên ngừng phụ trách / lưu trữ) không còn truy cập được.
- Trong một lộ trình: bài chính sau bài hiện tại bị khóa; bài mở rộng luôn mở.
"""
from sqlalchemy.orm import Session

from app.models.learning_path import (
    LEVELS,
    PATH_ACTIVE,
    PATH_ARCHIVED,
    PATH_TYPE_PERSONAL,
    PATH_TYPE_STANDARD,
    LearningPath,
)
from app.models.learning_path_topic import LearningPathTopic
from app.models.student_learning_path import (
    SLP_ARCHIVED,
    SLP_COMPLETED,
    SLP_IN_PROGRESS,
    SLP_NOT_STARTED,
    StudentLearningPath,
)
from app.models.student_teacher import StudentTeacher
from app.models.student_topic_progress import StudentTopicProgress
from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.service.expert_learning_path_service import (
    ExpertLearningPathService,
    LearningPathError,
    _approved_word_counts,
)
from app.service.learning_path_progress_service import LEVEL_LABELS, ensure_standard_paths

LEVEL_LOCKED = "LOCKED"


class StudentLearningPathService:
    # ── Truy cập ─────────────────────────────────────────────────────────────
    @staticmethod
    def _accessible_enrollment(db: Session, student: User, path_id: int) -> StudentLearningPath:
        enrollment = (
            db.query(StudentLearningPath)
            .join(LearningPath, LearningPath.id == StudentLearningPath.path_id)
            .filter(StudentLearningPath.student_id == student.id, StudentLearningPath.path_id == path_id)
            .first()
        )
        if enrollment is None:
            path = db.get(LearningPath, path_id)
            if path is not None and path.path_type == PATH_TYPE_STANDARD and db.query(StudentTeacher.id).filter(
                StudentTeacher.teacher_id == path.expert_id, StudentTeacher.student_id == student.id,
            ).first():
                raise LearningPathError("Cấp độ này đang khóa. Hãy hoàn thành cấp trước để mở khóa.", 403)
            raise LearningPathError("Không tìm thấy lộ trình.", 404)
        path = enrollment.path
        if enrollment.status == SLP_ARCHIVED or path.status == PATH_ARCHIVED:
            raise LearningPathError("Lộ trình này đã được lưu trữ.", 404)
        if path.path_type == PATH_TYPE_PERSONAL and path.status != PATH_ACTIVE:
            raise LearningPathError("Không tìm thấy lộ trình.", 404)
        return enrollment

    @staticmethod
    def _progress_rows(db: Session, student_id: int, enrollments) -> tuple[dict, dict]:
        lesson_ids = {t.lesson_id for e in enrollments for t in e.path.topics}
        rows = {
            row.lesson_id: row
            for row in db.query(StudentTopicProgress).filter(
                StudentTopicProgress.student_id == student_id,
                StudentTopicProgress.lesson_id.in_(lesson_ids or [0]),
            )
        }
        return rows, _approved_word_counts(db, lesson_ids)

    @staticmethod
    def _summary(data: dict) -> dict:
        """Bản rút gọn của một lộ trình cho trang tổng quan (không kèm danh sách bài)."""
        main = [t for t in data["topics"] if not t["is_optional"]]
        current = next((t for t in main if t["topic_id"] == data["current_topic_id"]), None)
        return {
            "enrollment_id": data["enrollment_id"],
            "path_id": data["path_id"],
            "path_type": data["path_type"],
            "level": data["level"],
            "title": data["title"],
            "status": data["status"],
            "progress": data["progress"],
            "avg_score": data["avg_score"],
            "has_topics": data["has_topics"],
            "completed_topics": sum(1 for t in main if t["status"] == "COMPLETED"),
            "total_topics": len(main),
            "current_topic": current,
        }

    # ── GET /student/learning-paths ──────────────────────────────────────────
    def overview(self, db: Session, student: User) -> dict:
        expert_ids = [
            teacher_id for (teacher_id,) in db.query(StudentTeacher.teacher_id)
            .filter(StudentTeacher.student_id == student.id)
            .order_by(StudentTeacher.created_at, StudentTeacher.id)
        ]
        for expert_id in expert_ids:
            ensure_standard_paths(db, expert_id)
        db.commit()

        enrollments = (
            db.query(StudentLearningPath)
            .filter(
                StudentLearningPath.student_id == student.id,
                StudentLearningPath.expert_id.in_(expert_ids or [0]),
                StudentLearningPath.status != SLP_ARCHIVED,
            )
            .all()
        )
        enrollments = [
            e for e in enrollments
            if e.path.status != PATH_ARCHIVED
            and (e.path.path_type == PATH_TYPE_STANDARD or e.path.status == PATH_ACTIVE)
        ]
        rows, word_counts = self._progress_rows(db, student.id, enrollments)
        details = {e.id: ExpertLearningPathService._enrollment_data(e, rows, word_counts) for e in enrollments}

        groups = []
        for expert_id in expert_ids:
            expert = db.get(User, expert_id)
            standard_paths = {
                p.level: p for p in db.query(LearningPath).filter(
                    LearningPath.expert_id == expert_id, LearningPath.path_type == PATH_TYPE_STANDARD,
                )
            }
            mine = [e for e in enrollments if e.expert_id == expert_id]
            by_path = {e.path_id: e for e in mine}

            levels = []
            for level in LEVELS:
                path = standard_paths.get(level)
                enrollment = by_path.get(path.id) if path else None
                summary = self._summary(details[enrollment.id]) if enrollment else None
                levels.append({
                    "level": level,
                    "label": LEVEL_LABELS[level],
                    "path_id": path.id if path else None,
                    "status": enrollment.status if enrollment else LEVEL_LOCKED,
                    "progress": enrollment.progress if enrollment else 0.0,
                    "has_topics": summary["has_topics"] if summary else None,
                })
            current = next(
                (lv for lv in reversed(levels) if lv["status"] in (SLP_NOT_STARTED, SLP_IN_PROGRESS)),
                None,
            )
            current_summary = None
            if current:
                current_summary = self._summary(details[by_path[current["path_id"]].id])

            personal = [
                self._summary(details[e.id])
                for e in sorted(mine, key=lambda e: e.path_id)
                if e.path.path_type == PATH_TYPE_PERSONAL
            ]
            groups.append({
                "expert_id": expert_id,
                "expert_name": expert.full_name if expert else "",
                "level_assigned": any(lv["status"] != LEVEL_LOCKED for lv in levels),
                "current_level": current["level"] if current else None,
                "levels": levels,
                "current_path": current_summary,
                "personal_paths": personal,
            })

        return {"experts": groups, "continue_learning": self._continue_card(enrollments, details, groups)}

    @staticmethod
    def _continue_card(enrollments, details, groups) -> dict | None:
        """Thẻ "Học tiếp nào": lộ trình đang học được cập nhật gần nhất, kèm bài hiện tại."""
        names = {g["expert_id"]: g["expert_name"] for g in groups}
        candidates = [
            e for e in enrollments
            if e.status in (SLP_NOT_STARTED, SLP_IN_PROGRESS) and e.current_topic_id is not None
        ]
        if not candidates:
            return None
        # Ưu tiên lộ trình đang học dở, sau đó lộ trình vừa được cập nhật gần nhất.
        best = max(candidates, key=lambda e: (e.status == SLP_IN_PROGRESS, e.updated_at, e.id))
        data = details[best.id]
        topic = next(t for t in data["topics"] if t["topic_id"] == data["current_topic_id"])
        return {
            "path_id": data["path_id"],
            "path_title": data["title"],
            "path_type": data["path_type"],
            "level": data["level"],
            "expert_id": best.expert_id,
            "expert_name": names.get(best.expert_id, ""),
            "progress": data["progress"],
            "topic_id": topic["topic_id"],
            "lesson_id": topic["lesson_id"],
            "lesson_title": topic["lesson_title"],
            "completed_words": topic["completed_words"],
            "total_words": topic["total_words"],
        }

    # ── GET /student/learning-paths/{path_id} ────────────────────────────────
    def detail(self, db: Session, student: User, path_id: int) -> dict:
        enrollment = self._accessible_enrollment(db, student, path_id)
        rows, word_counts = self._progress_rows(db, student.id, [enrollment])
        data = ExpertLearningPathService._enrollment_data(enrollment, rows, word_counts)
        path = enrollment.path
        for topic in data["topics"]:
            if topic["is_locked"]:
                topic["status"] = "LOCKED"
        return {
            **{k: v for k, v in data.items() if k != "topics"},
            "description": path.description,
            "goal": path.goal,
            "duration": path.duration,
            "expert_id": path.expert_id,
            "expert_name": path.expert.full_name if path.expert else "",
            "main_topics": [t for t in data["topics"] if not t["is_optional"]],
            "extra_topics": [t for t in data["topics"] if t["is_optional"]],
        }

    # ── Chặn bài chính đang khóa ─────────────────────────────────────────────
    def assert_topic_accessible(self, db: Session, student: User, path_id: int, topic_id: int):
        """Trả về (enrollment, topic) nếu học viên được vào bài; ngược lại ném LearningPathError.

        Dùng cho API xem bài trong lộ trình, và nên gọi lại ở API luyện tập trước khi lưu kết quả.
        """
        enrollment = self._accessible_enrollment(db, student, path_id)
        topic = (
            db.query(LearningPathTopic)
            .filter(LearningPathTopic.id == topic_id, LearningPathTopic.path_id == path_id)
            .first()
        )
        if topic is None:
            raise LearningPathError("Không tìm thấy bài học trong lộ trình.", 404)
        if topic.is_optional or enrollment.status == SLP_COMPLETED:
            return enrollment, topic
        rows, word_counts = self._progress_rows(db, student.id, [enrollment])
        data = ExpertLearningPathService._enrollment_data(enrollment, rows, word_counts)
        item = next(t for t in data["topics"] if t["topic_id"] == topic.id)
        if item["is_locked"]:
            raise LearningPathError("Bài học này đang khóa. Hãy hoàn thành bài trước để mở khóa.", 403)
        return enrollment, topic

    # ── GET /student/learning-paths/{path_id}/topics/{topic_id} ──────────────
    def topic(self, db: Session, student: User, path_id: int, topic_id: int) -> dict:
        _, topic = self.assert_topic_accessible(db, student, path_id, topic_id)
        lesson = topic.lesson
        row = (
            db.query(StudentTopicProgress)
            .filter(StudentTopicProgress.student_id == student.id, StudentTopicProgress.lesson_id == lesson.id)
            .first()
        )
        words = (
            db.query(Vocabulary)
            .filter(Vocabulary.lesson_id == lesson.id, Vocabulary.approval_status == "approved")
            .order_by(Vocabulary.order, Vocabulary.id)
            .all()
        )
        return {
            "path_id": path_id,
            "topic_id": topic.id,
            "is_optional": topic.is_optional,
            "lesson_id": lesson.id,
            "lesson_title": lesson.title,
            "lesson_description": lesson.description,
            "status": row.status if row else "NOT_STARTED",
            "completed_words": row.completed_words if row else 0,
            "total_words": len(words),
            "avg_score": row.avg_score if row else None,
            "vocabularies": [
                {"id": w.id, "word": w.word, "pronunciation": w.pronunciation, "order": w.order or 0}
                for w in words
            ],
        }


student_learning_path_service = StudentLearningPathService()
