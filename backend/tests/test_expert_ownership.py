"""Phân quyền dữ liệu theo Expert: danh mục, bài học, từ vựng (và đích đính kèm học liệu).

Expert A = "expert", Expert B = "expert2" (tests/chat_fixtures.seed_users).
Chạy: venv\\Scripts\\python -m unittest tests.test_expert_ownership   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.learning_resource_controller import learning_resource_router
from app.controller.lesson_controller import lesson_router
from app.controller.vocabulary_controller import vocabulary_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.learning_resource import LearningResource
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.vocabulary import Vocabulary
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class ExpertOwnershipTests(unittest.TestCase):
    def setUp(self):
        Session = make_session_factory()
        db = Session()
        self.ids = seed_users(db)
        a, b = self.ids["expert"], self.ids["expert2"]

        shared = LessonCategory(name="Dùng chung", expert_id=None)
        cat_a = LessonCategory(name="Động vật", expert_id=a)
        cat_b = LessonCategory(name="Động vật", expert_id=b)  # cùng tên, khác chủ → hợp lệ
        db.add_all([shared, cat_a, cat_b])
        db.flush()
        lesson_a = Lesson(category_id=shared.id, creator_id=a, title="Bài của A", level="BEGINNER")
        lesson_a2 = Lesson(category_id=cat_a.id, creator_id=a, title="Bài 2 của A", level="BEGINNER")
        lesson_b = Lesson(category_id=cat_b.id, creator_id=b, title="Bài của B", level="BEGINNER")
        lesson_b_shared = Lesson(category_id=shared.id, creator_id=b, title="Bài chung của B", level="BEGINNER")
        db.add_all([lesson_a, lesson_a2, lesson_b, lesson_b_shared])
        db.flush()
        vocab_a = Vocabulary(lesson_id=lesson_a.id, word="Cat")
        vocab_b = Vocabulary(lesson_id=lesson_b.id, word="Dog")
        vocab_b_shared = Vocabulary(lesson_id=lesson_b_shared.id, word="Bird")
        db.add_all([vocab_a, vocab_b, vocab_b_shared])
        db.flush()
        image_a = LearningResource(
            expert_id=a, name="Ảnh của A", resource_type="IMAGE",
            object_key="k/a.png", mime_type="image/png", file_size=10,
        )
        db.add(image_a)
        db.commit()
        self.cat = {"shared": shared.id, "a": cat_a.id, "b": cat_b.id}
        self.lesson = {"a": lesson_a.id, "a2": lesson_a2.id, "b": lesson_b.id, "b_shared": lesson_b_shared.id}
        self.vocab = {"a": vocab_a.id, "b": vocab_b.id, "b_shared": vocab_b_shared.id}
        self.resource_a = image_a.id
        self.users = {key: load_user(db, user_id) for key, user_id in self.ids.items()}
        db.close()
        self.current = None

        app = FastAPI()

        # Giống AuthMiddleware: user đã xác thực gắn vào request.state
        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        for router in (lesson_router, vocabulary_router, learning_resource_router):
            app.include_router(router, prefix="/api")

        def override_db():
            session = Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)
        self.addCleanup(Session.kw["bind"].dispose)

    def as_user(self, key):
        self.current = self.users[key]
        return self.client

    def category_form(self, name, **extra):
        return {"name": name, "description": "", "order": "0", **extra}

    def lesson_form(self, category_id, title="Bài mới", **extra):
        return {"category_id": str(category_id), "title": title, "level": "BEGINNER", "order": "0", **extra}

    # 1 + 2. Danh mục ─────────────────────────────────────────────────────────
    def test_1_expert_lists_only_own_categories(self):
        body = self.as_user("expert").get("/api/lesson-categories").json()
        ids = {item["id"] for item in body["data"]}
        self.assertEqual(ids, {self.cat["a"]})  # không thấy danh mục của Admin hay Expert khác
        self.assertEqual(body["pagination"]["total"], 1)
        self.assertEqual((body["data"][0]["is_shared"], body["data"][0]["can_edit"]), (False, True))

    def test_2_expert_cannot_access_other_expert_category(self):
        api = self.as_user("expert")
        cat_b = self.cat["b"]
        self.assertEqual(api.get(f"/api/lesson-categories/{cat_b}").status_code, 404)
        self.assertEqual(api.put(f"/api/lesson-categories/{cat_b}", data=self.category_form("X")).status_code, 404)
        self.assertEqual(api.delete(f"/api/lesson-categories/{cat_b}").status_code, 404)

    def test_admin_category_is_hidden_from_experts(self):
        admin_cat = self.cat["shared"]
        api = self.as_user("expert")
        self.assertEqual(api.get(f"/api/lesson-categories/{admin_cat}").status_code, 404)
        self.assertEqual(api.put(f"/api/lesson-categories/{admin_cat}", data=self.category_form("Đổi")).status_code, 404)
        self.assertEqual(api.delete(f"/api/lesson-categories/{admin_cat}").status_code, 404)
        # Không tạo được bài học trong danh mục của Admin
        self.assertNotEqual(api.post("/api/lessons", data=self.lesson_form(admin_cat)).status_code, 201)

    def test_category_name_unique_per_owner(self):
        api = self.as_user("expert")
        self.assertEqual(api.post("/api/lesson-categories", data=self.category_form("động vật")).status_code, 409)
        # Danh mục của Admin không chiếm tên của Expert
        self.assertEqual(api.post("/api/lesson-categories", data=self.category_form("Dùng chung")).status_code, 201)
        # Expert B tạo "Màu sắc", Expert A vẫn tạo được "Màu sắc" của riêng mình
        self.assertEqual(self.as_user("expert2").post("/api/lesson-categories", data=self.category_form("Màu sắc")).status_code, 201)
        self.assertEqual(self.as_user("expert").post("/api/lesson-categories", data=self.category_form("Màu sắc")).status_code, 201)

    # 3–5. Bài học ─────────────────────────────────────────────────────────────
    def test_3_expert_lists_only_own_lessons(self):
        api = self.as_user("expert")
        for params in ({}, {"mine": "false"}, {"category_id": self.cat["shared"]}):
            body = api.get("/api/lessons", params=params).json()
            titles = {item["title"] for item in body["data"]}
            self.assertTrue(titles <= {"Bài của A", "Bài 2 của A"}, (params, titles))
        all_titles = {i["title"] for i in api.get("/api/lessons").json()["data"]}
        self.assertEqual(all_titles, {"Bài của A", "Bài 2 của A"})

    def test_4_expert_cannot_view_other_expert_lesson(self):
        self.assertEqual(self.as_user("expert").get(f"/api/lessons/{self.lesson['b']}").status_code, 404)

    def test_5_expert_cannot_update_delete_or_resubmit_other_expert_lesson(self):
        api = self.as_user("expert")
        lesson_b = self.lesson["b"]
        self.assertEqual(api.put(f"/api/lessons/{lesson_b}", data=self.lesson_form(self.cat["shared"])).status_code, 404)
        self.assertEqual(api.delete(f"/api/lessons/{lesson_b}").status_code, 404)
        self.assertEqual(api.post(f"/api/lessons/{lesson_b}/resubmit").status_code, 404)
        detail = self.as_user("expert2").get(f"/api/lessons/{lesson_b}").json()["data"]
        self.assertEqual(detail["title"], "Bài của B")  # không bị đổi

    def test_lesson_category_must_be_own(self):
        api = self.as_user("expert")
        self.assertEqual(api.post("/api/lessons", data=self.lesson_form(self.cat["b"])).status_code, 404)
        self.assertEqual(
            api.put(f"/api/lessons/{self.lesson['a']}", data=self.lesson_form(self.cat["b"], "Đổi")).status_code, 404
        )
        self.assertEqual(api.post("/api/lessons", data=self.lesson_form(self.cat["shared"])).status_code, 404)
        self.assertEqual(api.post("/api/lessons", data=self.lesson_form(self.cat["a"])).status_code, 201)

    # 6–8. Từ vựng ─────────────────────────────────────────────────────────────
    def test_6_expert_cannot_list_vocabularies_of_other_expert_lesson(self):
        api = self.as_user("expert")
        self.assertEqual(api.get(f"/api/lessons/{self.lesson['b']}/vocabularies").status_code, 404)
        own = api.get(f"/api/lessons/{self.lesson['a']}/vocabularies").json()["data"]
        self.assertEqual([v["word"] for v in own], ["Cat"])

    def test_7_expert_cannot_create_vocabulary_in_other_expert_lesson(self):
        response = self.as_user("expert").post(
            f"/api/lessons/{self.lesson['b']}/vocabularies", data={"word": "Hack", "order": "0"}
        )
        self.assertEqual(response.status_code, 404)
        words = [v["word"] for v in self.as_user("expert2").get(f"/api/lessons/{self.lesson['b']}/vocabularies").json()["data"]]
        self.assertEqual(words, ["Dog"])

    def test_8_expert_cannot_update_or_delete_other_expert_vocabulary(self):
        api = self.as_user("expert")
        lesson_b, vocab_b = self.lesson["b"], self.vocab["b"]
        form = {"word": "Hack", "order": "0"}
        self.assertEqual(api.get(f"/api/lessons/{lesson_b}/vocabularies/{vocab_b}").status_code, 404)
        self.assertEqual(api.put(f"/api/lessons/{lesson_b}/vocabularies/{vocab_b}", data=form).status_code, 404)
        self.assertEqual(api.delete(f"/api/lessons/{lesson_b}/vocabularies/{vocab_b}").status_code, 404)
        # dùng bài học của chính mình trong đường dẫn nhưng id từ vựng của B → vẫn không được
        lesson_a = self.lesson["a"]
        self.assertEqual(api.put(f"/api/lessons/{lesson_a}/vocabularies/{vocab_b}", data=form).status_code, 404)
        self.assertEqual(api.delete(f"/api/lessons/{lesson_a}/vocabularies/{vocab_b}").status_code, 404)

    # 9. Không giả mạo expert_id / creator_id ──────────────────────────────────
    def test_9_spoofed_owner_fields_are_ignored(self):
        api = self.as_user("expert")
        a, b = self.ids["expert"], self.ids["expert2"]
        created = api.post(
            "/api/lesson-categories", data=self.category_form("Giả mạo", expert_id=str(b))
        ).json()["data"]
        self.assertEqual(created["expert_id"], a)
        lesson = api.post(
            "/api/lessons",
            data=self.lesson_form(self.cat["a"], "Bài giả mạo", creator_id=str(b), expert_id=str(b)),
        ).json()["data"]
        self.assertEqual(lesson["created_by"], a)
        listed = api.get("/api/lessons", params={"creator_id": b, "expert_id": b}).json()["data"]
        self.assertTrue(all(item["created_by"] == a for item in listed))
        # sửa bài của mình kèm creator_id của B → chủ sở hữu không đổi
        updated = api.put(
            f"/api/lessons/{self.lesson['a']}",
            data=self.lesson_form(self.cat["a"], "Đã sửa", creator_id=str(b)),
        ).json()["data"]
        self.assertEqual(updated["created_by"], a)
        self.assertEqual(self.as_user("expert2").get(f"/api/lessons/{self.lesson['a']}").status_code, 404)

    # 10. Admin ────────────────────────────────────────────────────────────────
    def test_10_admin_sees_and_manages_everything(self):
        api = self.as_user("admin")
        categories = {item["id"] for item in api.get("/api/lesson-categories").json()["data"]}
        self.assertEqual(categories, set(self.cat.values()))
        lessons = {item["id"] for item in api.get("/api/lessons").json()["data"]}
        self.assertEqual(lessons, set(self.lesson.values()))
        self.assertEqual(api.get(f"/api/lessons/{self.lesson['b']}").status_code, 200)
        vocab = api.get(f"/api/lessons/{self.lesson['b']}/vocabularies").json()["data"]
        self.assertEqual([v["word"] for v in vocab], ["Dog"])
        self.assertEqual(
            api.put(f"/api/lesson-categories/{self.cat['shared']}", data=self.category_form("Dùng chung mới")).status_code,
            200,
        )
        # Admin tạo danh mục → danh mục của Admin (expert_id NULL, Expert không thấy)
        created = api.post("/api/lesson-categories", data=self.category_form("Hệ thống")).json()["data"]
        self.assertTrue(created["is_shared"])
        self.assertIsNone(created["expert_id"])
        # mine=true: Admin chỉ lấy bài của chính mình (không có)
        self.assertEqual(api.get("/api/lessons", params={"mine": "true"}).json()["data"], [])

    # Kho học liệu: đích đính kèm theo cùng quy tắc ────────────────────────────
    def test_learning_resource_attach_targets_follow_ownership(self):
        api = self.as_user("expert")
        base = "/api/expert/learning-resources"
        # Danh mục của Admin: Expert không thấy, không đính kèm được
        self.assertEqual(api.get(f"{base}/categories/{self.cat['shared']}/vocabularies").status_code, 404)
        words = [v["word"] for v in api.get(f"{base}/categories/{self.cat['a']}/vocabularies").json()["data"]]
        self.assertEqual(words, [])
        self.assertEqual(api.get(f"{base}/categories/{self.cat['b']}/vocabularies").status_code, 404)
        attach = f"{base}/{self.resource_a}/attachments"
        self.assertEqual(api.post(attach, json={"target_type": "CATEGORY", "target_id": self.cat["b"]}).status_code, 404)
        self.assertEqual(api.post(attach, json={"target_type": "VOCABULARY", "target_id": self.vocab["b"]}).status_code, 404)
        self.assertEqual(api.post(attach, json={"target_type": "VOCABULARY", "target_id": self.vocab["b_shared"]}).status_code, 404)
        self.assertEqual(api.post(attach, json={"target_type": "CATEGORY", "target_id": self.cat["shared"]}).status_code, 404)
        self.assertEqual(api.post(attach, json={"target_type": "CATEGORY", "target_id": self.cat["a"]}).status_code, 201)
        self.assertEqual(api.post(attach, json={"target_type": "VOCABULARY", "target_id": self.vocab["a"]}).status_code, 201)


if __name__ == "__main__":
    unittest.main()
