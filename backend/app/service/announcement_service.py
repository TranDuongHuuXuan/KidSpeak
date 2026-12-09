"""Admin soạn và gửi thông báo (bản tin) tới học viên / giảng viên.

- Bản nháp: sửa, xóa thoải mái; chưa ai thấy.
- Gửi: mỗi tài khoản ĐANG HOẠT ĐỘNG thuộc nhóm nhận có một dòng notifications (hiện ở chuông).
  "Tất cả" = học viên + giảng viên (không gửi cho Admin). Tài khoản tạo sau lúc gửi không nhận.
- Đã gửi: không sửa / xóa được; muốn sửa thì thu hồi trước.
- Thu hồi: xóa các dòng notifications của bản tin (kể cả đã đọc) và đưa về bản nháp.
"""
from datetime import datetime

from sqlalchemy import case, func, insert, or_
from sqlalchemy.orm import Session, joinedload

from app.models.announcement import (
    AUDIENCE_ALL,
    AUDIENCE_EXPERT,
    AUDIENCE_STUDENT,
    STATUS_DRAFT,
    STATUS_SENT,
    Announcement,
)
from app.models.notification import Notification
from app.models.role import Role
from app.models.user import User

NOTIFICATION_TYPE = "announcement"
TITLE_MAX = 150
CONTENT_MAX = 2000

AUDIENCE_ROLES = {
    AUDIENCE_ALL: ("STUDENT", "EXPERT"),
    AUDIENCE_EXPERT: ("EXPERT",),
    AUDIENCE_STUDENT: ("STUDENT",),
}
AUDIENCE_LABELS = {AUDIENCE_ALL: "tất cả người dùng", AUDIENCE_EXPERT: "giáo viên", AUDIENCE_STUDENT: "học viên"}


class AnnouncementError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _clean(title: str, content: str) -> tuple[str, str]:
    title, content = (title or "").strip(), (content or "").strip()
    if not title:
        raise AnnouncementError("Vui lòng nhập tiêu đề.")
    if len(title) > TITLE_MAX:
        raise AnnouncementError(f"Tiêu đề tối đa {TITLE_MAX} ký tự.")
    if not content:
        raise AnnouncementError("Vui lòng nhập nội dung.")
    if len(content) > CONTENT_MAX:
        raise AnnouncementError(f"Nội dung tối đa {CONTENT_MAX} ký tự.")
    return title, content


class AnnouncementService:
    # ── Đọc ──────────────────────────────────────────────────────────────────
    def list(self, db: Session, *, q: str | None, status: str | None, audience: str | None,
             skip: int, limit: int) -> tuple[list[dict], int]:
        query = db.query(Announcement)
        if q and q.strip():
            needle = f"%{q.strip()}%"
            query = query.filter(or_(Announcement.title.ilike(needle), Announcement.content.ilike(needle)))
        if status:
            query = query.filter(Announcement.status == status)
        if audience:
            query = query.filter(Announcement.audience == audience)
        total = query.count()
        # Bản nháp lên đầu, sau đó mới nhất trước.
        rows = (
            query.options(joinedload(Announcement.creator))
            .order_by(
                case((Announcement.status == STATUS_DRAFT, 0), else_=1),
                func.coalesce(Announcement.sent_at, Announcement.created_at).desc(),
                Announcement.id.desc(),
            )
            .offset(skip)
            .limit(limit)
            .all()
        )
        read_counts = self._read_counts(db, [row.id for row in rows if row.status == STATUS_SENT])
        return [self._item(row, read_counts.get(row.id, 0)) for row in rows], total

    def get(self, db: Session, announcement_id: int) -> dict:
        row = self._get(db, announcement_id)
        return self._item(row, self._read_counts(db, [row.id]).get(row.id, 0))

    @staticmethod
    def _recipients_query(db: Session, audience: str):
        roles = AUDIENCE_ROLES.get(audience)
        if roles is None:
            raise AnnouncementError("Đối tượng nhận không hợp lệ.")
        return (
            db.query(User.id)
            .join(Role, Role.id == User.role_id)
            .filter(User.is_active.is_(True), func.upper(Role.name).in_(roles))
        )

    def audience_count(self, db: Session, audience: str) -> int:
        return self._recipients_query(db, audience).count()

    # ── Bản nháp ─────────────────────────────────────────────────────────────
    def create(self, db: Session, admin: User, data) -> dict:
        title, content = _clean(data.title, data.content)
        now = datetime.utcnow()
        row = Announcement(
            title=title, content=content, audience=data.audience, type=data.type,
            status=STATUS_DRAFT, recipient_count=0, created_by=admin.id, created_at=now, updated_at=now,
        )
        db.add(row)
        db.commit()
        return self.get(db, row.id)

    def update(self, db: Session, announcement_id: int, data) -> dict:
        row = self._get(db, announcement_id, lock=True)
        self._ensure_draft(row, "sửa")
        row.title, row.content = _clean(data.title, data.content)
        row.audience, row.type = data.audience, data.type
        row.updated_at = datetime.utcnow()
        db.commit()
        return self.get(db, row.id)

    def delete(self, db: Session, announcement_id: int) -> None:
        row = self._get(db, announcement_id, lock=True)
        self._ensure_draft(row, "xóa")
        db.delete(row)
        db.commit()

    # ── Gửi / thu hồi ────────────────────────────────────────────────────────
    def send(self, db: Session, announcement_id: int) -> dict:
        row = self._get(db, announcement_id, lock=True)  # khóa dòng: bấm gửi 2 lần không gửi trùng
        if row.status == STATUS_SENT:
            raise AnnouncementError("Thông báo này đã được gửi.", 409)
        recipient_ids = [user_id for (user_id,) in self._recipients_query(db, row.audience).all()]
        if not recipient_ids:
            db.rollback()
            raise AnnouncementError(f"Chưa có {AUDIENCE_LABELS[row.audience]} nào đang hoạt động để nhận thông báo.")

        now = datetime.utcnow()
        try:
            db.execute(insert(Notification), [
                {
                    "user_id": user_id, "title": row.title, "content": row.content,
                    "type": NOTIFICATION_TYPE, "url": None, "is_read": False,
                    "announcement_id": row.id, "created_at": now,
                }
                for user_id in recipient_ids
            ])
            row.status = STATUS_SENT
            row.sent_at = now
            row.recipient_count = len(recipient_ids)
            row.updated_at = now
            db.commit()
        except Exception:
            db.rollback()
            raise
        return self.get(db, row.id)

    def recall(self, db: Session, announcement_id: int) -> dict:
        row = self._get(db, announcement_id, lock=True)
        if row.status != STATUS_SENT:
            raise AnnouncementError("Thông báo này chưa được gửi nên không cần thu hồi.", 409)
        try:
            db.query(Notification).filter(Notification.announcement_id == row.id).delete(synchronize_session=False)
            row.status = STATUS_DRAFT
            row.sent_at = None
            row.recipient_count = 0
            row.updated_at = datetime.utcnow()
            db.commit()
        except Exception:
            db.rollback()
            raise
        return self.get(db, row.id)

    # ── Helpers ──────────────────────────────────────────────────────────────
    @staticmethod
    def _get(db: Session, announcement_id: int, lock: bool = False) -> Announcement:
        query = db.query(Announcement).filter(Announcement.id == announcement_id)
        if lock:
            query = query.with_for_update()
        row = query.first()
        if row is None:
            raise AnnouncementError("Không tìm thấy thông báo.", 404)
        return row

    @staticmethod
    def _ensure_draft(row: Announcement, action: str) -> None:
        if row.status != STATUS_DRAFT:
            raise AnnouncementError(f"Thông báo đã gửi nên không thể {action}. Hãy thu hồi trước.", 409)

    @staticmethod
    def _read_counts(db: Session, ids: list[int]) -> dict[int, int]:
        if not ids:
            return {}
        rows = (
            db.query(Notification.announcement_id, func.count(Notification.id))
            .filter(Notification.announcement_id.in_(ids), Notification.is_read.is_(True))
            .group_by(Notification.announcement_id)
            .all()
        )
        return dict(rows)

    @staticmethod
    def _item(row: Announcement, read_count: int) -> dict:
        return {
            "id": row.id,
            "title": row.title,
            "content": row.content,
            "audience": row.audience,
            "type": row.type,
            "status": row.status,
            "recipient_count": row.recipient_count or 0,
            "read_count": read_count,
            "created_by_name": row.creator.full_name if row.creator else None,
            "sent_at": row.sent_at,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }


announcement_service = AnnouncementService()
