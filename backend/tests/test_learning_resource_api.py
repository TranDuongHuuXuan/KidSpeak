"""Test API Kho học liệu của Expert (SQLite + storage giả thay MinIO).

Chạy: venv\\Scripts\\python -m unittest tests.test_learning_resource_api   (trong thư mục backend)
"""
import io
import unittest
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.controller.learning_resource_controller import learning_resource_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.learning_resource import LearningResource
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.resource_usage import ResourceUsage
from app.models.vocabulary import Vocabulary
from app.service.learning_resource_service import learning_resource_service
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class FakeResourceStorage:
    def __init__(self):
        self.objects = {}
        self.fail_put = False

    def put_bytes(self, object_key, data, content_type, metadata):
        from app.service.media_storage_service import MediaStorageError

        if self.fail_put:
            raise MediaStorageError("simulated outage")
        self.objects[object_key] = {"data": data, "content_type": content_type}

    def sign_url(self, object_key, *_args, **_kwargs):
        return f"https://minio.test/{object_key}"

    def delete_file(self, object_key):
        self.objects.pop(object_key, None)


def png_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(output, "PNG")
    return output.getvalue()


def zip_bytes() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("readme.txt", "xin chao")
    return output.getvalue()


class LearningResourceApiTests(unittest.TestCase):
    def setUp(self):
        Session = make_session_factory()
        db = Session()
        self.ids = seed_users(db)
        self._seed_content(db)
        self.users = {key: load_user(db, user_id) for key, user_id in self.ids.items()}
        db.close()
        self.current = None

        self.storage = FakeResourceStorage()
        original_storage = learning_resource_service.storage
        learning_resource_service.storage = self.storage
        self.addCleanup(setattr, learning_resource_service, "storage", original_storage)

        app = FastAPI()
        app.include_router(learning_resource_router, prefix="/api")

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

    def _seed_content(self, db):
        expert = self.ids["expert"]
        animals = LessonCategory(name="Động vật")
        colors = LessonCategory(name="Màu sắc")
        db.add_all([animals, colors])
        db.flush()
        pets = Lesson(category_id=animals.id, creator_id=expert, title="Thú cưng")
        rainbow = Lesson(category_id=colors.id, creator_id=expert, title="Cầu vồng")
        db.add_all([pets, rainbow])
        db.flush()
        cat = Vocabulary(lesson_id=pets.id, word="Cat")
        db.add(cat)
        db.flush()

        def resource(name, rtype, key, **extra):
            item = LearningResource(
                expert_id=extra.pop("expert_id", expert), name=name, resource_type=rtype,
                object_key=key, mime_type="image/png", file_size=100, **extra,
            )
            db.add(item)
            db.flush()
            return item

        cat_image = resource("Ảnh mèo", "IMAGE", "k/1.png")              # dùng cho từ vựng Cat (Động vật)
        lesson_image = resource("Ảnh cầu vồng", "IMAGE", "k/2.png")     # dùng cho bài Cầu vồng (Màu sắc)
        resource("Ảnh chưa dùng", "IMAGE", "k/3.png")
        resource("Ảnh bị từ chối", "IMAGE", "k/4.png", reject_status=True, reject_reason="Mờ")
        resource("Giáo án", "DOCUMENT", "k/5.pdf")
        resource("Ảnh của expert khác", "IMAGE", "k/6.png", expert_id=self.ids["expert2"])
        db.add_all([
            ResourceUsage(resource_id=cat_image.id, target_type="VOCABULARY", target_id=cat.id),
            ResourceUsage(resource_id=lesson_image.id, target_type="LESSON", target_id=rainbow.id),
        ])
        db.commit()
        self.category_ids = {"animals": animals.id, "colors": colors.id}
        self.lesson_ids = {"pets": pets.id, "rainbow": rainbow.id}

    def as_user(self, key):
        self.current = self.users[key]
        return self.client

    def names(self, **params):
        body = self.as_user("expert").get("/api/expert/learning-resources", params=params).json()
        return {item["name"] for item in body["data"]}, body

    # ── Danh sách ────────────────────────────────────────────────────────────
    def test_list_by_type_only_returns_own_resources(self):
        names, body = self.names(resource_type="IMAGE")
        self.assertEqual(names, {"Ảnh mèo", "Ảnh cầu vồng", "Ảnh chưa dùng", "Ảnh bị từ chối"})
        self.assertEqual(body["pagination"]["total"], 4)
        self.assertTrue(all(item["url"].startswith("https://minio.test/") for item in body["data"]))

    def test_filter_by_derived_status(self):
        self.assertEqual(self.names(resource_type="IMAGE", status="UNUSED")[0], {"Ảnh chưa dùng"})
        self.assertEqual(self.names(resource_type="IMAGE", status="IN_USE")[0], {"Ảnh mèo", "Ảnh cầu vồng"})
        rejected = self.names(resource_type="IMAGE", status="REJECTED")[1]["data"]
        self.assertEqual([item["reject_reason"] for item in rejected], ["Mờ"])

    def test_filter_by_category_and_lesson(self):
        self.assertEqual(self.names(category_id=self.category_ids["animals"])[0], {"Ảnh mèo"})
        self.assertEqual(self.names(category_id=self.category_ids["colors"])[0], {"Ảnh cầu vồng"})
        self.assertEqual(self.names(lesson_id=self.lesson_ids["pets"])[0], {"Ảnh mèo"})
        self.assertEqual(self.names(lesson_id=self.lesson_ids["rainbow"])[0], {"Ảnh cầu vồng"})

    def test_usage_details_include_lesson_and_category_names(self):
        data = self.names(lesson_id=self.lesson_ids["pets"])[1]["data"]
        usage = data[0]["usages"][0]
        self.assertEqual(usage["target_type"], "VOCABULARY")
        self.assertEqual(usage["target_name"], "Cat")
        self.assertEqual(usage["lesson_title"], "Thú cưng")
        self.assertEqual(usage["category_name"], "Động vật")

    def test_pagination(self):
        body = self.names(resource_type="IMAGE", skip=3, limit=2)[1]
        self.assertEqual(len(body["data"]), 1)
        self.assertTrue(body["pagination"]["has_prev"])
        self.assertFalse(body["pagination"]["has_next"])

    def test_summary_counts_per_type(self):
        body = self.as_user("expert").get("/api/expert/learning-resources/summary").json()
        counts = {item["resource_type"]: item["count"] for item in body["data"]}
        self.assertEqual(counts["IMAGE"], 4)
        self.assertEqual(counts["DOCUMENT"], 1)
        self.assertEqual(counts["VIDEO"], 0)
        self.assertEqual(len(counts), 6)

    def test_non_expert_is_forbidden(self):
        self.assertEqual(self.as_user("student").get("/api/expert/learning-resources").status_code, 403)

    # ── Tạo mới ──────────────────────────────────────────────────────────────
    def create(self, name, resource_type, filename, data, content_type="application/octet-stream"):
        return self.as_user("expert").post(
            "/api/expert/learning-resources",
            data={"name": name, "resource_type": resource_type},
            files={"file": (filename, data, content_type)},
        )

    def test_create_image_uploads_and_saves(self):
        response = self.create("  Ảnh con chó ", "IMAGE", "dog.png", png_bytes(), "image/png")
        self.assertEqual(response.status_code, 201, response.text)
        item = response.json()["data"]
        self.assertEqual(item["name"], "Ảnh con chó")
        self.assertEqual(item["resource_type"], "IMAGE")
        self.assertEqual(item["mime_type"], "image/png")
        self.assertEqual(item["status"], "UNUSED")
        [object_key] = self.storage.objects
        self.assertTrue(object_key.startswith(f"learning-resources/{self.ids['expert']}/image/"))
        self.assertNotIn("dog", object_key)

    def test_create_archive(self):
        response = self.create("Bộ học liệu", "ARCHIVE", "bo.zip", zip_bytes())
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["data"]["mime_type"], "application/zip")

    def test_create_rejects_extension_of_other_type(self):
        response = self.create("Sai loại", "IMAGE", "file.zip", zip_bytes())
        self.assertEqual(response.status_code, 415)
        self.assertEqual(self.storage.objects, {})

    def test_create_rejects_fake_content(self):
        response = self.create("Giả mạo", "ARCHIVE", "fake.zip", b"not really a zip")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.storage.objects, {})

    def test_create_reports_storage_outage(self):
        self.storage.fail_put = True
        response = self.create("Ảnh", "IMAGE", "a.png", png_bytes(), "image/png")
        self.assertEqual(response.status_code, 502)


if __name__ == "__main__":
    unittest.main()
