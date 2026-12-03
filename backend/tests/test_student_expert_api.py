"""API "Đăng ký giáo viên học tập" (/api/student/experts).

Người dùng mẫu: tests/chat_fixtures.seed_users — "expert" đã liên kết với "student", "expert2" chưa.
Chạy: venv\\Scripts\\python -m unittest tests.test_student_expert_api   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.student_expert_controller import student_expert_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.notification import Notification
from app.models.student_teacher import StudentTeacher
from app.models.user import User
from app.models.vocabulary import Vocabulary
from tests.chat_fixtures import load_user, make_session_factory, seed_users

BASE = "/api/student/experts"


class StudentExpertApiTests(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        db = self.Session()
        self.ids = seed_users(db)
        e1, e2 = self.ids["expert"], self.ids["expert2"]
        animals = LessonCategory(name="Động vật", expert_id=e2)
        draft_cat = LessonCategory(name="Nháp", expert_id=e2)
        db.add_all([animals, draft_cat])
        db.flush()
        public = Lesson(category_id=animals.id, creator_id=e2, title="Thú cưng", level="BEGINNER",
                        approval_status="approved", is_active=True)
        pending = Lesson(category_id=draft_cat.id, creator_id=e2, title="Chưa duyệt", level="BEGINNER",
                         approval_status="pending", is_active=False)
        db.add_all([public, pending])
        db.flush()
        db.add_all([
            Vocabulary(lesson_id=public.id, word="mèo", approval_status="approved", order=1),
            Vocabulary(lesson_id=public.id, word="chó", approval_status="pending", order=2),
            Vocabulary(lesson_id=pending.id, word="bí mật", approval_status="pending"),
        ])
        db.commit()
        self.cat = {"animals": animals.id, "draft": draft_cat.id}
        self.lesson = {"public": public.id, "pending": pending.id}
        self.users = {key: load_user(db, uid) for key, uid in self.ids.items()}
        db.close()
        self.current = self.users["student"]

        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        app.include_router(student_expert_router, prefix="/api")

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

    def data(self, response, status=200):
        self.assertEqual(response.status_code, status, response.text)
        return response.json()["data"]

    def test_list_shows_experts_with_real_counts_and_enrollment(self):
        body = self.client.get(BASE).json()
        by_id = {item["id"]: item for item in body["data"]}
        self.assertEqual(set(by_id), {self.ids["expert"], self.ids["expert2"]})
        self.assertEqual(by_id[self.ids["expert"]]["enrollment_status"], "ENROLLED")
        e2 = by_id[self.ids["expert2"]]
        self.assertEqual((e2["enrollment_status"], e2["lesson_count"], e2["category_count"]), ("NONE", 1, 1))
        self.assertIsNone(e2["specialty"])  # không bịa dữ liệu
        self.assertEqual(e2["email"], "expert2@kidspeak.test")
        self.assertEqual(body["pagination"]["total"], 2)

    def test_search_and_pagination(self):
        found = self.data(self.client.get(BASE, params={"search": "minh"}))
        self.assertEqual([e["id"] for e in found], [self.ids["expert2"]])
        page = self.client.get(BASE, params={"limit": 1, "skip": 1}).json()
        self.assertEqual(len(page["data"]), 1)
        self.assertEqual(page["pagination"]["current_page"], 2)

    def test_inactive_expert_hidden_unless_enrolled(self):
        db = self.Session()
        db.get(User, self.ids["expert2"]).is_active = False
        db.commit()
        db.close()
        ids = {e["id"] for e in self.data(self.client.get(BASE))}
        self.assertNotIn(self.ids["expert2"], ids)
        self.assertEqual(self.client.get(f"{BASE}/{self.ids['expert2']}").status_code, 404)
        self.assertEqual(self.client.post(f"{BASE}/{self.ids['expert2']}/enroll").status_code, 409)

    def test_detail_only_lists_categories_with_public_lessons(self):
        detail = self.data(self.client.get(f"{BASE}/{self.ids['expert2']}"))
        self.assertEqual([c["name"] for c in detail["categories"]], ["Động vật"])
        self.assertEqual(detail["categories"][0]["lesson_count"], 1)
        # Admin / học viên không phải giảng viên → 404
        self.assertEqual(self.client.get(f"{BASE}/{self.ids['admin']}").status_code, 404)

    def test_category_lessons_and_preview_hide_unapproved_content(self):
        e2 = self.ids["expert2"]
        lessons = self.data(self.client.get(f"{BASE}/{e2}/categories/{self.cat['animals']}/lessons"))
        self.assertEqual([(l["title"], l["vocabulary_count"]) for l in lessons], [("Thú cưng", 1)])
        self.assertEqual(self.client.get(f"{BASE}/{e2}/categories/{self.cat['draft']}/lessons").status_code, 404)
        preview = self.data(self.client.get(f"{BASE}/{e2}/lessons/{self.lesson['public']}"))
        self.assertEqual([w["word"] for w in preview["vocabularies"]], ["mèo"])  # từ chưa duyệt bị ẩn
        self.assertEqual(self.client.get(f"{BASE}/{e2}/lessons/{self.lesson['pending']}").status_code, 404)
        # Bài thuộc giảng viên khác không xem được qua đường dẫn của giảng viên này
        self.assertEqual(self.client.get(f"{BASE}/{self.ids['expert']}/lessons/{self.lesson['public']}").status_code, 404)

    def test_enroll_creates_link_once_and_notifies_expert(self):
        e2 = self.ids["expert2"]
        first = self.data(self.client.post(f"{BASE}/{e2}/enroll"))
        self.assertEqual((first["enrollment_status"], first["created"]), ("ENROLLED", True))
        again = self.data(self.client.post(f"{BASE}/{e2}/enroll"))
        self.assertEqual((again["enrollment_status"], again["created"]), ("ENROLLED", False))
        db = self.Session()
        links = db.query(StudentTeacher).filter_by(teacher_id=e2, student_id=self.ids["student"]).count()
        notes = db.query(Notification).filter_by(user_id=e2, type="student_enrollment").count()
        db.close()
        self.assertEqual((links, notes), (1, 1))
        detail = self.data(self.client.get(f"{BASE}/{e2}"))
        self.assertEqual((detail["enrollment_status"], detail["student_count"]), ("ENROLLED", 1))

    def test_only_students_can_use_api(self):
        self.current = self.users["expert"]
        self.assertEqual(self.client.get(BASE).status_code, 403)
        self.assertEqual(self.client.post(f"{BASE}/{self.ids['expert2']}/enroll").status_code, 403)


if __name__ == "__main__":
    unittest.main()
