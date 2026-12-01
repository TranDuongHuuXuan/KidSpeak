"""Dữ liệu dùng chung cho các test chat (SQLite in-memory, bật foreign key)."""
from sqlalchemy import create_engine, event
from sqlalchemy.orm import joinedload, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  — đăng ký mọi model vào Base.metadata
from app.core.database import Base
from app.core.roles import ADMIN_ROLE_ID, EXPERT_ROLE_ID, STUDENT_ROLE_ID
from app.models.role import Role
from app.models.student_teacher import StudentTeacher
from app.models.user import User


def make_session_factory(database_path: str | None = None):
    """SQLite cho test.

    Mặc định: in-memory dùng chung MỘT kết nối (nhanh, đủ cho test tuần tự).
    database_path: file SQLite, mỗi session một kết nối riêng như PostgreSQL thật —
    dùng cho test WebSocket, nơi nhiều luồng truy cập DB đồng thời (một kết nối
    dùng chung khiến rollback của luồng này xóa mất thay đổi chưa commit của luồng khác).
    """
    if database_path:
        engine = create_engine(
            f"sqlite:///{database_path}",
            connect_args={"check_same_thread": False, "timeout": 15},
        )
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False)


def seed_users(db) -> dict[str, int]:
    """Tạo người dùng mẫu; expert ↔ student có liên kết student_teachers, expert2 thì không."""
    db.add_all([
        Role(id=ADMIN_ROLE_ID, name="ADMIN"),
        Role(id=STUDENT_ROLE_ID, name="STUDENT"),
        Role(id=EXPERT_ROLE_ID, name="EXPERT"),
    ])
    specs = {
        "admin": ("Quản trị viên", ADMIN_ROLE_ID, True),
        "admin2": ("Quản trị viên 2", ADMIN_ROLE_ID, True),
        "expert": ("Chuyên gia Lan", EXPERT_ROLE_ID, True),
        "expert2": ("Chuyên gia Minh", EXPERT_ROLE_ID, True),
        "student": ("Học sinh An", STUDENT_ROLE_ID, True),
        "student2": ("Học sinh Bình", STUDENT_ROLE_ID, True),
        "locked_student": ("Học sinh bị khóa", STUDENT_ROLE_ID, False),
    }
    users = {}
    for key, (name, role_id, active) in specs.items():
        user = User(full_name=name, email=f"{key}@kidspeak.test", password="x", role_id=role_id, is_active=active)
        db.add(user)
        users[key] = user
    db.flush()
    db.add(StudentTeacher(teacher_id=users["expert"].id, student_id=users["student"].id))
    db.add(StudentTeacher(teacher_id=users["expert"].id, student_id=users["locked_student"].id))
    db.commit()
    return {key: user.id for key, user in users.items()}


class FakeStorage:
    """Thay MinIO trong test: lưu object trong dict, có thể giả lập lỗi upload."""

    def __init__(self):
        self.objects: dict[str, dict] = {}
        self.fail_put = False

    def put_bytes(self, object_key, data, content_type, metadata):
        from app.service.media_storage_service import MediaStorageError

        if self.fail_put:
            raise MediaStorageError("simulated MinIO outage")
        self.objects[object_key] = {"data": data, "content_type": content_type, "metadata": metadata}

    def delete_file(self, object_key):
        from app.service.media_storage_service import MediaNotFoundError

        if self.objects.pop(object_key, None) is None:
            raise MediaNotFoundError("missing")

    def delete_many(self, object_keys):
        deleted = [key for key in object_keys if self.objects.pop(key, None) is not None]
        return {"deleted": deleted, "failed": [key for key in object_keys if key not in deleted]}

    def sign_url(self, object_key, download_name=None, force_download=False):
        mode = "attachment" if force_download else "inline"
        return f"https://media.test/{object_key}?disposition={mode}"

    def get_file_url(self, object_key, download_name=None, force_download=False):
        from app.service.media_storage_service import MediaNotFoundError

        if object_key not in self.objects:
            raise MediaNotFoundError("missing")
        return self.sign_url(object_key, download_name, force_download)


def load_user(db, user_id: int) -> User:
    """Nạp user kèm role rồi tách khỏi session — giống user do AuthMiddleware gắn vào request."""
    user = db.query(User).options(joinedload(User.role)).filter(User.id == user_id).one()
    db.expunge(user)
    return user
