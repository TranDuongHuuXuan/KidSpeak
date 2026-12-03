"""Hook ORM cho lộ trình học tập.

Khi một dòng student_teachers bị xóa qua ORM (db.delete(link)), các lộ trình của cặp
(giảng viên, học sinh) được chuyển sang ARCHIVED ngay trong cùng transaction — bất kể API nào
thực hiện việc xóa. Lưu ý: xóa hàng loạt kiểu query(...).delete() KHÔNG đi qua hook này; khi đó
hãy gọi expert_learning_path_service.archive_for_unlink() thủ công.
"""
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models.student_teacher import StudentTeacher


@event.listens_for(Session, "before_flush")
def _archive_paths_on_unlink(session, _flush_context, _instances):
    unlinked = [obj for obj in session.deleted if isinstance(obj, StudentTeacher)]
    if not unlinked:
        return
    # Import muộn để tránh vòng import models ↔ service.
    from app.service.expert_learning_path_service import expert_learning_path_service

    for link in unlinked:
        expert_learning_path_service.archive_for_unlink(session, link.teacher_id, link.student_id)
