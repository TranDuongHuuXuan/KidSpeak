"""Admin › Thông báo: /api/admin/announcements.

Chạy: venv\\Scripts\\python -m unittest tests.test_admin_announcements   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.admin_announcement_controller import admin_announcement_router
from app.controller.notification_controller import notification_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.announcement import Announcement
from app.models.notification import Notification
from tests.chat_fixtures import load_user, make_session_factory, seed_users

BASE = "/api/admin/announcements"


class AdminAnnouncementApiTests(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        db = self.Session()
        self.ids = seed_users(db)  # 2 học viên + 1 học viên bị khóa, 2 giáo viên, 2 admin
        self.users = {key: load_user(db, uid) for key, uid in self.ids.items()}
        db.close()
        self.current = self.users["admin"]

        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        app.include_router(admin_announcement_router, prefix="/api")
        app.include_router(notification_router, prefix="/api")

        def override_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)
        self.addCleanup(self.Session.kw["bind"].dispose)

    def as_user(self, key):
        self.current = self.users[key]
        return self.client

    def create(self, **overrides):
        body = {"title": "Bảo trì hệ thống", "content": "Tạm ngưng 22h–23h.", "audience": "ALL", "type": "system"}
        body.update(overrides)
        response = self.as_user("admin").post(BASE, json=body)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["data"]

    def bell(self, key):
        return self.as_user(key).get("/api/notifications").json()["data"]

    def notification_count(self):
        db = self.Session()
        try:
            return db.query(Notification).count()
        finally:
            db.close()

    # ── Bản nháp ─────────────────────────────────────────────────────────────
    def test_create_edit_delete_draft(self):
        item = self.create(title="  Thử thách tuần  ", audience="STUDENT", type="event")
        self.assertEqual((item["title"], item["status"], item["recipient_count"]), ("Thử thách tuần", "draft", 0))
        self.assertEqual(item["created_by_name"], "Quản trị viên")
        self.assertEqual(self.bell("student"), [])  # bản nháp: chưa ai thấy

        res = self.as_user("admin").patch(f"{BASE}/{item['id']}", json={
            "title": "Thử thách phát âm", "content": "Luyện 5 từ mới.", "audience": "EXPERT", "type": "update",
        })
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual((res.json()["data"]["title"], res.json()["data"]["audience"]), ("Thử thách phát âm", "EXPERT"))

        self.assertEqual(self.as_user("admin").delete(f"{BASE}/{item['id']}").status_code, 200)
        self.assertEqual(self.as_user("admin").get(BASE).json()["data"], [])

    def test_validation_messages(self):
        cases = [
            ({"title": "   "}, "Vui lòng nhập tiêu đề."),
            ({"title": "x" * 151}, "Tiêu đề tối đa 150 ký tự."),
            ({"content": ""}, "Vui lòng nhập nội dung."),
            ({"content": "x" * 2001}, "Nội dung tối đa 2000 ký tự."),
        ]
        for overrides, message in cases:
            with self.subTest(message=message):
                body = {"title": "T", "content": "C", "audience": "ALL", "type": "system", **overrides}
                res = self.as_user("admin").post(BASE, json=body)
                self.assertEqual(res.status_code, 400)
                self.assertEqual(res.json()["detail"], message)

    # ── Gửi ──────────────────────────────────────────────────────────────────
    def test_send_to_students_only_reaches_active_students(self):
        item = self.create(audience="STUDENT")
        self.assertEqual(self.as_user("admin").get(f"{BASE}/audience-count", params={"audience": "STUDENT"}).json()["data"]["count"], 2)
        res = self.as_user("admin").post(f"{BASE}/{item['id']}/send")
        self.assertEqual(res.status_code, 200, res.text)
        sent = res.json()["data"]
        self.assertEqual((sent["status"], sent["recipient_count"], sent["read_count"]), ("sent", 2, 0))
        self.assertIsNotNone(sent["sent_at"])

        [note] = self.bell("student")
        self.assertEqual((note["title"], note["message"], note["type"]), ("Bảo trì hệ thống", "Tạm ngưng 22h–23h.", "announcement"))
        self.assertEqual(len(self.bell("student2")), 1)
        for key in ("expert", "admin", "locked_student"):
            with self.subTest(user=key):
                self.assertEqual(self.bell(key), [])

    def test_send_to_all_reaches_students_and_experts_not_admins(self):
        item = self.create(audience="ALL")
        sent = self.as_user("admin").post(f"{BASE}/{item['id']}/send").json()["data"]
        self.assertEqual(sent["recipient_count"], 4)
        self.assertEqual(len(self.bell("expert2")), 1)
        self.assertEqual(self.bell("admin2"), [])

    def test_send_twice_is_rejected_without_duplicates(self):
        item = self.create(audience="EXPERT")
        self.as_user("admin").post(f"{BASE}/{item['id']}/send")
        res = self.as_user("admin").post(f"{BASE}/{item['id']}/send")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(self.notification_count(), 2)

    def test_sent_announcement_cannot_be_edited_or_deleted(self):
        item = self.create()
        self.as_user("admin").post(f"{BASE}/{item['id']}/send")
        body = {"title": "Sửa", "content": "Sửa", "audience": "ALL", "type": "system"}
        res = self.as_user("admin").patch(f"{BASE}/{item['id']}", json=body)
        self.assertEqual(res.status_code, 409)
        self.assertIn("thu hồi trước", res.json()["detail"])
        self.assertEqual(self.as_user("admin").delete(f"{BASE}/{item['id']}").status_code, 409)

    def test_read_count(self):
        item = self.create(audience="STUDENT")
        self.as_user("admin").post(f"{BASE}/{item['id']}/send")
        [note] = self.bell("student")
        self.as_user("student").patch(f"/api/notifications/{note['id']}/read")
        [listed] = self.as_user("admin").get(BASE).json()["data"]
        self.assertEqual((listed["recipient_count"], listed["read_count"]), (2, 1))

    # ── Thu hồi ──────────────────────────────────────────────────────────────
    def test_recall_removes_from_bells_and_returns_to_draft(self):
        item = self.create()
        self.as_user("admin").post(f"{BASE}/{item['id']}/send")
        [note] = self.bell("student")
        self.as_user("student").patch(f"/api/notifications/{note['id']}/read")  # đã đọc vẫn bị thu hồi

        res = self.as_user("admin").post(f"{BASE}/{item['id']}/recall")
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual((data["status"], data["recipient_count"], data["sent_at"]), ("draft", 0, None))
        self.assertEqual(self.bell("student"), [])
        self.assertEqual(self.notification_count(), 0)
        # Thu hồi rồi thì sửa và gửi lại được
        body = {"title": "Bảo trì (giờ mới)", "content": "23h–24h.", "audience": "ALL", "type": "system"}
        self.assertEqual(self.as_user("admin").patch(f"{BASE}/{item['id']}", json=body).status_code, 200)
        self.assertEqual(self.as_user("admin").post(f"{BASE}/{item['id']}/send").status_code, 200)
        self.assertEqual(self.bell("student")[0]["title"], "Bảo trì (giờ mới)")

    def test_recall_draft_is_rejected(self):
        item = self.create()
        self.assertEqual(self.as_user("admin").post(f"{BASE}/{item['id']}/recall").status_code, 409)

    def test_deleting_announcement_row_cascades_notifications(self):
        item = self.create()
        self.as_user("admin").post(f"{BASE}/{item['id']}/send")
        db = self.Session()
        try:
            db.query(Announcement).filter_by(id=item["id"]).delete()
            db.commit()
            self.assertEqual(db.query(Notification).count(), 0)
        finally:
            db.close()

    # ── Danh sách & quyền ────────────────────────────────────────────────────
    def test_list_filters_and_order(self):
        first = self.create(title="Cũ", audience="STUDENT")
        self.as_user("admin").post(f"{BASE}/{first['id']}/send")
        self.create(title="Nháp mới", audience="EXPERT", content="Hướng dẫn tạo bài")
        listed = self.as_user("admin").get(BASE).json()
        self.assertEqual([i["title"] for i in listed["data"]], ["Nháp mới", "Cũ"])  # bản nháp lên đầu
        self.assertEqual(listed["pagination"]["total"], 2)
        q = lambda **p: [i["title"] for i in self.as_user("admin").get(BASE, params=p).json()["data"]]
        self.assertEqual(q(status="sent"), ["Cũ"])
        self.assertEqual(q(audience="EXPERT"), ["Nháp mới"])
        self.assertEqual(q(q="hướng dẫn"), ["Nháp mới"])

    def test_only_admin(self):
        item = self.create()
        for key in ("expert", "student"):
            with self.subTest(user=key):
                client = self.as_user(key)
                self.assertEqual(client.get(BASE).status_code, 403)
                self.assertEqual(client.post(f"{BASE}/{item['id']}/send").status_code, 403)

    def test_unknown_announcement(self):
        self.assertEqual(self.as_user("admin").post(f"{BASE}/9999/send").status_code, 404)


if __name__ == "__main__":
    unittest.main()
