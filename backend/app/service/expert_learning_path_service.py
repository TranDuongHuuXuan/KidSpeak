"""Nghiệp vụ lộ trình học tập phía giảng viên (Expert) — bước 3.

Mọi thao tác đều giới hạn trong dữ liệu của chính Expert đang đăng nhập (expert_id lấy từ JWT).
Tiến độ học sinh được tính ở learning_path_progress_service.
"""
from datetime import datetime

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.learning_path import (
    LEVELS,
    MAX_ACTIVE_PERSONAL_PATHS,
    PATH_ARCHIVED,
    PATH_DRAFT,
    PATH_TYPE_PERSONAL,
    PATH_TYPE_STANDARD,
    LearningPath,
)
from app.models.learning_path_topic import LearningPathTopic
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.notification import Notification
from app.models.student_learning_path import (
    SLP_ARCHIVED,
    SLP_SKIPPED,
    StudentLearningPath,
)
from app.models.student_teacher import StudentTeacher
from app.models.student_topic_progress import TOPIC_NOT_STARTED, StudentTopicProgress
from app.models.user import User
from app.models.vocabulary import Vocabulary
from app.service.learning_path_progress_service import (
    LEVEL_LABELS,
    NOTIFY_TYPE,
    ensure_standard_paths,
    learning_path_progress_service as progress_service,
)
from app.service.ownership import path_lesson_scope_condition, selectable_path_lessons_condition


class LearningPathError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _approved_word_counts(db: Session, lesson_ids) -> dict[int, int]:
    if not lesson_ids:
        return {}
    return dict(
        db.query(Vocabulary.lesson_id, func.count(Vocabulary.id))
        .filter(Vocabulary.lesson_id.in_(lesson_ids), Vocabulary.approval_status == "approved")
        .group_by(Vocabulary.lesson_id)
        .all()
    )


class ExpertLearningPathService:
    # ── Hỗ trợ ───────────────────────────────────────────────────────────────
    @staticmethod
    def _owned_path(db: Session, expert: User, path_id: int, *, lock: bool = False) -> LearningPath:
        query = db.query(LearningPath).filter(LearningPath.id == path_id, LearningPath.expert_id == expert.id)
        if lock:
            query = query.with_for_update()
        path = query.first()
        if path is None:
            raise LearningPathError("Không tìm thấy lộ trình.", 404)
        return path

    @staticmethod
    def _student_link(db: Session, expert: User, student_id: int, *, lock: bool = False) -> StudentTeacher:
        query = db.query(StudentTeacher).filter(
            StudentTeacher.teacher_id == expert.id, StudentTeacher.student_id == student_id,
        )
        if lock:
            # Khóa dòng liên kết (expert, student): mọi thao tác tạo lộ trình riêng cho cùng cặp
            # này phải xếp hàng, nên không thể vượt giới hạn 3 khi gửi nhiều request cùng lúc.
            query = query.with_for_update()
        link = query.first()
        if link is None:
            raise LearningPathError("Học viên này không do bạn phụ trách.", 404)
        return link

    @staticmethod
    def _path_data(path: LearningPath, *, with_topics: bool = False) -> dict:
        topics = sorted(path.topics, key=lambda t: (t.order, t.id))
        data = {
            "id": path.id,
            "expert_id": path.expert_id,
            "path_type": path.path_type,
            "level": path.level,
            "student_id": path.student_id,
            "student_name": path.student.full_name if path.student else None,
            "title": path.title,
            "description": path.description,
            "goal": path.goal,
            "duration": path.duration,
            "status": path.status,
            "topic_count": len(topics),
            "main_topic_count": sum(1 for t in topics if not t.is_optional),
            "created_at": path.created_at,
            "updated_at": path.updated_at,
        }
        if with_topics:
            data["topics"] = [
                {
                    "id": t.id,
                    "lesson_id": t.lesson_id,
                    "lesson_title": t.lesson.title if t.lesson else "",
                    "order": t.order,
                    "is_optional": t.is_optional,
                }
                for t in topics
            ]
        return data

    # ── Danh sách / chi tiết ─────────────────────────────────────────────────
    def list_paths(self, db: Session, expert: User, path_type: str | None, student_id: int | None) -> list[dict]:
        ensure_standard_paths(db, expert.id)  # giảng viên cũ / tạo bằng tay vẫn luôn có đủ 3 lộ trình
        db.commit()
        query = db.query(LearningPath).filter(LearningPath.expert_id == expert.id)
        if path_type:
            query = query.filter(LearningPath.path_type == path_type)
        if student_id:
            query = query.filter(LearningPath.student_id == student_id)
        paths = query.all()
        level_rank = {level: i for i, level in enumerate(LEVELS)}
        paths.sort(key=lambda p: (p.path_type != PATH_TYPE_STANDARD, level_rank.get(p.level, 9), p.id))
        return [self._path_data(p) for p in paths]

    def get_path(self, db: Session, expert: User, path_id: int) -> dict:
        return self._path_data(self._owned_path(db, expert, path_id), with_topics=True)

    # ── Sửa thông tin ────────────────────────────────────────────────────────
    def update_path(self, db: Session, expert: User, path_id: int, data) -> dict:
        path = self._owned_path(db, expert, path_id, lock=True)
        if path.status == PATH_ARCHIVED:
            raise LearningPathError("Lộ trình đã lưu trữ, không thể chỉnh sửa.", 409)
        fields = data.model_dump(exclude_unset=True)
        if "status" in fields and path.path_type == PATH_TYPE_STANDARD:
            raise LearningPathError("Không đổi trạng thái của lộ trình chuẩn.", 400)
        if "title" in fields:
            title = (fields["title"] or "").strip()
            if not title:
                raise LearningPathError("Tên lộ trình không được để trống.")
            path.title = title
        for name in ("description", "goal", "duration", "status"):
            if name in fields:
                value = fields[name]
                setattr(path, name, value.strip() if isinstance(value, str) and name != "status" else value)
        path.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(path)
        return self._path_data(path, with_topics=True)

    # ── Bài học trong lộ trình ───────────────────────────────────────────────
    @staticmethod
    def _unavailable_reason(lesson: Lesson, approved_words: int, audio_failed: bool) -> str | None:
        """Lý do bài học chưa thêm được vào lộ trình (None = thêm được)."""
        if lesson.approval_status == "rejected":
            return "Bị từ chối — cần sửa và gửi duyệt lại"
        if lesson.approval_status != "approved":
            return "Đang chờ Admin duyệt"
        if approved_words == 0:
            return "Chưa có từ vựng được duyệt"
        if not lesson.is_active:
            return "Lỗi tạo âm thanh — hãy tạo lại âm thanh" if audio_failed else "Đang tạo âm thanh"
        return None

    def selectable_lessons(self, db: Session, expert: User, search: str | None) -> list[dict]:
        """Bài học cho hộp "Thêm chủ đề".

        Chỉ bài do chính giảng viên tạo (không có bài dùng chung):
        - Bài sẵn sàng: selectable = True.
        - Bài chưa sẵn sàng: selectable = False + lý do, để giảng viên biết vì sao không chọn được.
        """
        query = (
            db.query(Lesson, LessonCategory.name)
            .outerjoin(LessonCategory, LessonCategory.id == Lesson.category_id)
            .filter(path_lesson_scope_condition(expert))
        )
        if search:
            query = query.filter(Lesson.title.ilike(f"%{search.strip()}%"))
        rows = query.order_by(Lesson.order, Lesson.id).limit(500).all()
        lesson_ids = [lesson.id for lesson, _ in rows]
        counts = _approved_word_counts(db, lesson_ids)
        failed_audio = {
            lesson_id
            for (lesson_id,) in db.query(Vocabulary.lesson_id).filter(
                Vocabulary.lesson_id.in_(lesson_ids or [0]),
                Vocabulary.approval_status == "approved",
                or_(
                    Vocabulary.audio_status == "failed",
                    Vocabulary.normal_audio_status == "failed",
                    Vocabulary.spelling_audio_status == "failed",
                ),
            ).distinct()
        }
        items = []
        for lesson, category_name in rows:
            reason = self._unavailable_reason(lesson, counts.get(lesson.id, 0), lesson.id in failed_audio)
            items.append({
                "id": lesson.id,
                "title": lesson.title,
                "level": lesson.level,
                "category_id": lesson.category_id,
                "category_name": category_name,
                "word_count": counts.get(lesson.id, 0),
                "selectable": reason is None,
                "unavailable_reason": reason,
            })
        items.sort(key=lambda item: not item["selectable"])  # bài chọn được lên trước, giữ thứ tự gốc
        return items

    def replace_topics(self, db: Session, expert: User, path_id: int, items) -> dict:
        """Thay toàn bộ danh sách bài học (thêm / xóa / sắp xếp / đánh dấu bài mở rộng trong một lần).

        Bài vẫn còn trong danh sách được giữ nguyên dòng (chỉ đổi order / is_optional), nên
        current_topic_id của học sinh trỏ vào chúng không bị mất. Sau đó tính lại tiến độ
        của mọi học sinh đang học lộ trình này.
        """
        path = self._owned_path(db, expert, path_id, lock=True)
        if path.status == PATH_ARCHIVED:
            raise LearningPathError("Lộ trình đã lưu trữ, không thể chỉnh sửa.", 409)

        lesson_ids = [item.lesson_id for item in items]
        if len(set(lesson_ids)) != len(lesson_ids):
            raise LearningPathError("Một bài học chỉ được xuất hiện một lần trong lộ trình.")

        existing = {topic.lesson_id: topic for topic in path.topics}
        new_ids = set(lesson_ids) - set(existing)
        if new_ids:
            allowed = {
                lesson_id
                for (lesson_id,) in db.query(Lesson.id).filter(
                    Lesson.id.in_(new_ids), selectable_path_lessons_condition(expert),
                )
            }
            invalid = sorted(new_ids - allowed)
            if invalid:
                raise LearningPathError(
                    "Chỉ chọn được bài học của chính bạn đã được duyệt, đã có âm thanh "
                    f"và có ít nhất 1 từ vựng được duyệt. Bài không hợp lệ: {invalid}",
                )

        removed = [topic for lesson_id, topic in existing.items() if lesson_id not in set(lesson_ids)]
        if removed:
            removed_ids = [topic.id for topic in removed]
            db.query(StudentLearningPath).filter(
                StudentLearningPath.current_topic_id.in_(removed_ids),
            ).update({StudentLearningPath.current_topic_id: None}, synchronize_session="fetch")
            for topic in removed:
                path.topics.remove(topic)  # delete-orphan → xóa dòng
            db.flush()

        for index, item in enumerate(items, start=1):
            topic = existing.get(item.lesson_id)
            if topic is None:
                topic = LearningPathTopic(lesson_id=item.lesson_id)
                path.topics.append(topic)
            topic.order = index
            topic.is_optional = item.is_optional
        path.updated_at = datetime.utcnow()
        db.flush()
        db.expire(path, ["topics"])

        recalculated = progress_service.recalculate_path_for_all_students(db, path.id)
        db.commit()
        db.refresh(path)
        data = self._path_data(path, with_topics=True)
        data["recalculated_students"] = recalculated
        return data

    # ── Lộ trình riêng ───────────────────────────────────────────────────────
    def create_personal(self, db: Session, expert: User, data) -> dict:
        self._student_link(db, expert, data.student_id, lock=True)
        active = (
            db.query(func.count(LearningPath.id))
            .filter(
                LearningPath.expert_id == expert.id,
                LearningPath.student_id == data.student_id,
                LearningPath.path_type == PATH_TYPE_PERSONAL,
                LearningPath.status != PATH_ARCHIVED,
            )
            .scalar()
        )
        if active >= MAX_ACTIVE_PERSONAL_PATHS:
            raise LearningPathError(
                f"Mỗi học viên chỉ có tối đa {MAX_ACTIVE_PERSONAL_PATHS} lộ trình riêng chưa lưu trữ. "
                "Hãy lưu trữ bớt một lộ trình cũ.",
                409,
            )
        title = data.title.strip()
        if not title:
            raise LearningPathError("Tên lộ trình không được để trống.")
        path = LearningPath(
            expert_id=expert.id,
            path_type=PATH_TYPE_PERSONAL,
            student_id=data.student_id,
            level=data.level,
            title=title,
            description=data.description,
            goal=data.goal,
            duration=data.duration,
            status=PATH_DRAFT,
        )
        db.add(path)
        db.flush()
        db.add(StudentLearningPath(student_id=data.student_id, path_id=path.id, expert_id=expert.id))
        db.commit()
        db.refresh(path)
        return self._path_data(path, with_topics=True)

    def archive_personal(self, db: Session, expert: User, path_id: int) -> dict:
        path = self._owned_path(db, expert, path_id, lock=True)
        if path.path_type != PATH_TYPE_PERSONAL:
            raise LearningPathError("Chỉ lưu trữ được lộ trình riêng; lộ trình chuẩn luôn tồn tại.", 400)
        if path.status != PATH_ARCHIVED:
            path.status = PATH_ARCHIVED
            path.updated_at = datetime.utcnow()
            for enrollment in path.enrollments:
                enrollment.status = SLP_ARCHIVED
                enrollment.current_topic_id = None
            db.commit()
            db.refresh(path)
        return self._path_data(path, with_topics=True)

    # ── Gán cấp độ đầu vào ───────────────────────────────────────────────────
    def assign_level(self, db: Session, expert: User, student_id: int, level: str) -> list[dict]:
        """Xếp học viên mới vào một cấp: các cấp thấp hơn → SKIPPED, cấp đầu vào được mở,
        các cấp cao hơn chưa có bản ghi (còn khóa cho tới khi lên cấp)."""
        self._student_link(db, expert, student_id, lock=True)
        paths = ensure_standard_paths(db, expert.id)
        path_ids = [p.id for p in paths]
        already = (
            db.query(StudentLearningPath.id)
            .filter(
                StudentLearningPath.student_id == student_id,
                StudentLearningPath.path_id.in_(path_ids),
                StudentLearningPath.status != SLP_ARCHIVED,
            )
            .first()
        )
        if already:
            raise LearningPathError("Học viên đã được xếp cấp trong lộ trình chuẩn của bạn.", 409)

        entry_index = LEVELS.index(level)
        for path in paths[:entry_index]:
            enrollment = (
                db.query(StudentLearningPath)
                .filter(StudentLearningPath.student_id == student_id, StudentLearningPath.path_id == path.id)
                .first()
            )
            if enrollment is None:
                enrollment = StudentLearningPath(student_id=student_id, path_id=path.id, expert_id=expert.id)
                db.add(enrollment)
            enrollment.status = SLP_SKIPPED
            enrollment.current_topic_id = None
        db.flush()

        entry = progress_service.open_level(db, student_id, expert.id, level)
        progress_service.recalculate_enrollment(db, entry)
        db.add(Notification(
            user_id=student_id,
            title=f"Bạn được xếp vào cấp {LEVEL_LABELS[level]}",
            content=f"{expert.full_name} đã xếp bạn vào lộ trình cấp {LEVEL_LABELS[level]}.",
            type=NOTIFY_TYPE,
            url="/student/learning-paths",
        ))
        db.commit()
        return self.student_progress(db, expert, student_id)

    # ── Xem tiến độ học viên ─────────────────────────────────────────────────
    def student_progress(self, db: Session, expert: User, student_id: int) -> list[dict]:
        self._student_link(db, expert, student_id)
        enrollments = (
            db.query(StudentLearningPath)
            .filter(StudentLearningPath.student_id == student_id, StudentLearningPath.expert_id == expert.id)
            .all()
        )
        level_rank = {level: i for i, level in enumerate(LEVELS)}
        enrollments.sort(key=lambda e: (
            e.path.path_type != PATH_TYPE_STANDARD, level_rank.get(e.path.level, 9), e.path_id,
        ))

        lesson_ids = {t.lesson_id for e in enrollments for t in e.path.topics}
        rows = {
            row.lesson_id: row
            for row in db.query(StudentTopicProgress).filter(
                StudentTopicProgress.student_id == student_id,
                StudentTopicProgress.lesson_id.in_(lesson_ids or [0]),
            )
        }
        word_counts = _approved_word_counts(db, lesson_ids)
        return [self._enrollment_data(e, rows, word_counts) for e in enrollments]

    @staticmethod
    def _enrollment_data(enrollment: StudentLearningPath, rows: dict, word_counts: dict) -> dict:
        path = enrollment.path
        topics = sorted(path.topics, key=lambda t: (t.order, t.id))
        main = [t for t in topics if not t.is_optional]
        current_index = next((i for i, t in enumerate(main) if t.id == enrollment.current_topic_id), None)
        locked_ids = (
            {t.id for t in main[current_index + 1:]}
            if current_index is not None and enrollment.status not in (SLP_SKIPPED,)
            else set()
        )
        scores = [rows[t.lesson_id].avg_score for t in main
                  if t.lesson_id in rows and rows[t.lesson_id].avg_score is not None]

        def topic_item(topic):
            row = rows.get(topic.lesson_id)
            return {
                "topic_id": topic.id,
                "lesson_id": topic.lesson_id,
                "lesson_title": topic.lesson.title if topic.lesson else "",
                "order": topic.order,
                "is_optional": topic.is_optional,
                "status": row.status if row else TOPIC_NOT_STARTED,
                "is_locked": topic.id in locked_ids,
                "completed_words": row.completed_words if row else 0,
                "total_words": row.total_words if row else word_counts.get(topic.lesson_id, 0),
                "avg_score": row.avg_score if row else None,
            }

        return {
            "enrollment_id": enrollment.id,
            "path_id": path.id,
            "path_type": path.path_type,
            "level": path.level,
            "title": path.title,
            "path_status": path.status,
            "status": enrollment.status,
            "progress": enrollment.progress,
            "avg_score": round(sum(scores) / len(scores), 2) if scores else None,
            "current_topic_id": enrollment.current_topic_id,
            "has_topics": bool(main),
            "started_at": enrollment.started_at,
            "completed_at": enrollment.completed_at,
            "topics": [topic_item(t) for t in topics],
        }

    # ── Ngừng phụ trách học viên ─────────────────────────────────────────────
    @staticmethod
    def archive_for_unlink(db: Session, expert_id: int, student_id: int) -> None:
        """Gọi khi dòng student_teachers (expert, student) bị xóa: lưu trữ mọi lộ trình liên quan.

        - Lộ trình riêng của Expert dành cho học sinh → ARCHIVED.
        - Mọi bản ghi student_learning_paths của cặp (expert, student) → ARCHIVED.
        Không commit — chạy bên trong flush của thao tác xóa (xem app/models/learning_path_hooks.py).
        """
        now = datetime.utcnow()
        for path in db.query(LearningPath).filter(
            LearningPath.expert_id == expert_id,
            LearningPath.student_id == student_id,
            LearningPath.path_type == PATH_TYPE_PERSONAL,
            LearningPath.status != PATH_ARCHIVED,
        ):
            path.status = PATH_ARCHIVED
            path.updated_at = now
        for enrollment in db.query(StudentLearningPath).filter(
            StudentLearningPath.expert_id == expert_id,
            StudentLearningPath.student_id == student_id,
            StudentLearningPath.status != SLP_ARCHIVED,
        ):
            enrollment.status = SLP_ARCHIVED
            enrollment.current_topic_id = None
            enrollment.updated_at = now


expert_learning_path_service = ExpertLearningPathService()
