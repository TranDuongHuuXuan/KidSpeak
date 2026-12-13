"""Học viên đánh giá giảng viên: học viên gửi / sửa / xóa, giảng viên xem, admin ẩn / xóa.

Người dùng mẫu: tests/chat_fixtures.seed_users — "student" đã tham gia lớp "expert", chưa tham gia "expert2".
Chạy: venv\\Scripts\\python -m unittest tests.test_expert_reviews   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.expert_review_controller import admin_expert_review_router, expert_review_router
from app.controller.student_expert_controller import student_expert_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.lesson import Lesson
from app.models.notification import Notification
from app.models.review import Review
from app.models.student_teacher import StudentTeacher
from tests.chat_fixtures import load_user, make_session_factory, seed_users

STUDENT = "/api/student/experts"


class ExpertReviewApiTests(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        self.db = self.Session()
        self.addCleanup(self.Session.kw["bind"].dispose)
        self.addCleanup(self.db.close)
        self.ids = seed_users(self.db)
        self.expert, self.expert2 = self.ids["expert"], self.ids["expert2"]
        # student2 cũng tham gia lớp "expert" để có nhiều đánh giá.
        self.db.add(StudentTeacher(teacher_id=self.expert, student_id=self.ids["student2"]))
        self.db.commit()
        self.users = {key: load_user(self.db, uid) for key, uid in self.ids.items()}
        self.current = self.users["student"]

        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        for router in (student_expert_router, expert_review_router, admin_expert_review_router):
            app.include_router(router, prefix="/api")

        def override_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)

    def as_user(self, key):
        self.current = self.users[key]

    def review(self, rating, comment=None, expert=None, user="student"):
        self.as_user(user)
        return self.client.put(f"{STUDENT}/{expert or self.expert}/reviews/me",
                               json={"rating": rating, "comment": comment})

    # ── Học viên ─────────────────────────────────────────────────────────────
    def test_enrolled_student_creates_then_updates_single_review(self):
        response = self.review(4, "  Cô dạy dễ hiểu  ")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()["data"]
        self.assertTrue(data["created"])
        self.assertEqual(data["review"]["comment"], "Cô dạy dễ hiểu")
        self.assertEqual(data["summary"]["average"], 4.0)

        data = self.review(5, "Rất hay").json()["data"]
        self.assertFalse(data["created"])
        self.assertIsNotNone(data["review"]["updated_at"])
        self.assertEqual(self.db.query(Review).filter_by(expert_id=self.expert).count(), 1)

        notes = self.db.query(Notification).filter_by(user_id=self.expert, type="expert_review").all()
        self.assertEqual(len(notes), 1)  # chỉ báo lần đánh giá đầu, sửa thì không báo lại

    def test_not_enrolled_student_cannot_review(self):
        response = self.review(5, expert=self.expert2)
        self.assertEqual(response.status_code, 403)
        view = self.client.get(f"{STUDENT}/{self.expert2}/reviews").json()["data"]
        self.assertFalse(view["can_review"])
        self.assertIsNone(view["my_review"])

    def test_invalid_rating_and_long_comment_rejected(self):
        self.assertEqual(self.review(0).status_code, 422)
        self.assertEqual(self.review(6).status_code, 422)
        self.assertEqual(self.review(5, "a" * 1001).status_code, 422)

    def test_view_summary_distribution_and_list(self):
        self.review(5, "Tuyệt", user="student")
        self.review(3, None, user="student2")
        self.as_user("student")
        data = self.client.get(f"{STUDENT}/{self.expert}/reviews").json()["data"]
        self.assertEqual(data["summary"]["average"], 4.0)
        self.assertEqual(data["summary"]["total"], 2)
        self.assertEqual(data["summary"]["distribution"]["5"], 1)
        self.assertEqual(data["summary"]["distribution"]["3"], 1)
        self.assertTrue(data["can_review"])
        self.assertEqual(data["my_review"]["rating"], 5)
        self.assertEqual({item["author_name"] for item in data["items"]}, {"Học sinh An", "Học sinh Bình"})
        self.assertEqual(data["pagination"]["total"], 2)

    def test_delete_my_review(self):
        self.review(2)
        response = self.client.delete(f"{STUDENT}/{self.expert}/reviews/me")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["summary"]["total"], 0)
        self.assertEqual(self.client.delete(f"{STUDENT}/{self.expert}/reviews/me").status_code, 404)

    def test_expert_list_shows_rating_and_filters_by_min_rating(self):
        self.review(5, user="student")
        self.review(4, user="student2")
        self.as_user("student")
        items = {e["id"]: e for e in self.client.get(STUDENT).json()["data"]}
        self.assertEqual((items[self.expert]["rating_average"], items[self.expert]["rating_count"]), (4.5, 2))
        self.assertIsNone(items[self.expert2]["rating_average"])

        filtered = self.client.get(STUDENT, params={"min_rating": 4}).json()["data"]
        self.assertEqual([e["id"] for e in filtered], [self.expert])
        self.assertEqual(self.client.get(STUDENT, params={"min_rating": 5}).json()["data"], [])
        detail = self.client.get(f"{STUDENT}/{self.expert}").json()["data"]
        self.assertEqual(detail["rating_average"], 4.5)

    # ── Giảng viên ───────────────────────────────────────────────────────────
    def test_expert_sees_only_visible_reviews_about_self(self):
        self.review(5, "Hay", user="student")
        self.review(1, "Nội dung xấu", user="student2")
        hidden = self.db.query(Review).filter_by(comment="Nội dung xấu").one()
        hidden.is_hidden = True
        self.db.commit()

        self.as_user("expert")
        data = self.client.get("/api/expert/reviews").json()["data"]
        self.assertEqual([item["comment"] for item in data["items"]], ["Hay"])
        self.assertEqual(data["summary"]["average"], 5.0)

        self.as_user("expert2")
        self.assertEqual(self.client.get("/api/expert/reviews").json()["data"]["summary"]["total"], 0)
        self.as_user("student")
        self.assertEqual(self.client.get("/api/expert/reviews").status_code, 403)

    # ── Admin ────────────────────────────────────────────────────────────────
    def test_admin_hides_review_and_student_is_notified(self):
        self.review(1, "Nói bậy", user="student")
        review_id = self.db.query(Review).filter_by(comment="Nói bậy").one().id

        self.as_user("admin")
        response = self.client.patch(f"/api/admin/expert-reviews/{review_id}/visibility",
                                     json={"is_hidden": True, "reason": "Ngôn từ không phù hợp"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["data"]["is_hidden"])
        note = self.db.query(Notification).filter_by(user_id=self.ids["student"], type="expert_review_hidden").one()
        self.assertIn("Ngôn từ không phù hợp", note.content)

        # Ẩn: không hiện công khai, không tính điểm; người viết vẫn thấy của mình kèm cờ ẩn.
        self.as_user("student")
        data = self.client.get(f"{STUDENT}/{self.expert}/reviews").json()["data"]
        self.assertEqual(data["summary"]["total"], 0)
        self.assertEqual(data["items"], [])
        self.assertTrue(data["my_review"]["is_hidden"])
        # Học viên sửa nội dung không tự bỏ ẩn.
        self.assertTrue(self.review(3, "Xin lỗi cô").json()["data"]["review"]["is_hidden"])

        self.as_user("admin")
        listing = self.client.get("/api/admin/expert-reviews", params={"status": "hidden"}).json()["data"]
        self.assertEqual([item["id"] for item in listing["items"]], [review_id])
        self.assertEqual(listing["totals"], {"all": 1, "visible": 0, "hidden": 1})
        self.assertEqual(listing["items"][0]["expert_name"], "Chuyên gia Lan")

        self.client.patch(f"/api/admin/expert-reviews/{review_id}/visibility", json={"is_hidden": False})
        self.as_user("student")
        self.assertEqual(self.client.get(f"{STUDENT}/{self.expert}/reviews").json()["data"]["summary"]["total"], 1)

    def test_admin_filters_and_deletes(self):
        self.review(5, "Cô rất vui tính", user="student")
        self.review(2, "Bài hơi khó", user="student2")
        self.as_user("admin")
        by_rating = self.client.get("/api/admin/expert-reviews", params={"rating": 2}).json()["data"]["items"]
        self.assertEqual([item["comment"] for item in by_rating], ["Bài hơi khó"])
        by_text = self.client.get("/api/admin/expert-reviews", params={"search": "vui"}).json()["data"]["items"]
        self.assertEqual([item["comment"] for item in by_text], ["Cô rất vui tính"])

        review_id = by_rating[0]["id"]
        self.assertEqual(self.client.delete(f"/api/admin/expert-reviews/{review_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/admin/expert-reviews/{review_id}").status_code, 404)
        self.as_user("expert")
        self.assertEqual(self.client.get("/api/admin/expert-reviews").status_code, 403)

    def test_lesson_reviews_are_not_mixed_in(self):
        lesson = Lesson(creator_id=self.expert, title="Bài", level="BEGINNER", approval_status="approved", is_active=True)
        self.db.add(lesson)
        self.db.flush()
        self.db.add(Review(user_id=self.ids["student"], lesson_id=lesson.id, rating=1))
        self.db.commit()
        self.as_user("admin")
        self.assertEqual(self.client.get("/api/admin/expert-reviews").json()["data"]["totals"]["all"], 0)
        self.as_user("student")
        self.assertEqual(self.client.get(f"{STUDENT}/{self.expert}/reviews").json()["data"]["summary"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
