from sqlalchemy.orm import Session

from app.models.student_teacher import StudentTeacher
from app.models.user import User


class ExpertStudentRepository:
    @staticmethod
    def list_for_teacher(
        db: Session, teacher_id: int, skip: int = 0, limit: int = 20,
    ) -> tuple[list[tuple[User, StudentTeacher]], int]:
        """Học viên gắn với giáo viên, mới nhất trước. Trả (danh sách (user, link), tổng số)."""
        query = (
            db.query(User, StudentTeacher)
            .join(StudentTeacher, StudentTeacher.student_id == User.id)
            .filter(StudentTeacher.teacher_id == teacher_id)
        )
        total = query.count()
        rows = (
            query.order_by(StudentTeacher.created_at.desc(), StudentTeacher.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return rows, total


expert_student_repository = ExpertStudentRepository()
