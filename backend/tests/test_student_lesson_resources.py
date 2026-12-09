"""Tài liệu đính kèm của bài cho học sinh: GET /api/student/lessons/{id}/resources.

Chạy: venv\\Scripts\\python -m unittest tests.test_student_lesson_resources   (trong thư mục backend)
"""
import unittest
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller import student_lesson_controller as controller
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.learning_resource import LearningResource
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.resource_usage import ResourceUsage
from app.models.vocabulary import Vocabulary
from app.service.student_lesson_resource_service import StudentLessonResourceService
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class SigningStorage:
    def __init__(self):
        self.calls = []

    def sign_url(self, object_key, download_name=None, force_download=False):
        self.calls.append((object_key, download_name, force_download))
        return f"https://minio.test/{object_key}?{'dl' if force_download else 'view'}"


class StudentLessonResourcesTests(unittest.TestCase):
    def setUp(self):
        Session = make_session_factory()
        db = Session()
        ids = seed_users(db)
        expert = ids["expert"]
        category = LessonCategory(name="Động vật", expert_id=expert)
        other_category = LessonCategory(name="Màu sắc", expert_id=expert)
        db.add_all([category, other_category])
        db.flush()
        lesson = Lesson(category_id=category.id, creator_id=expert, title="Thú cưng",
                        approval_status="approved", is_active=True)
        other = Lesson(category_id=other_category.id, creator_id=expert, title="Cầu vồng",
                       approval_status="approved", is_active=True)
        hidden = Lesson(category_id=category.id, creator_id=expert, title="Chưa mở",
                        approval_status="pending", is_active=False)
        db.add_all([lesson, other, hidden])
        db.flush()
        cat = Vocabulary(lesson_id=lesson.id, word="con mèo", approval_status="approved")
        dog = Vocabulary(lesson_id=lesson.id, word="con chó", approval_status="approved")
        pending_word = Vocabulary(lesson_id=lesson.id, word="con gà", approval_status="pending")
        red = Vocabulary(lesson_id=other.id, word="màu đỏ", approval_status="approved")
        db.add_all([cat, dog, pending_word, red])
        db.flush()

        def resource(name, rtype, key, **extra):
            item = LearningResource(expert_id=expert, name=name, resource_type=rtype, object_key=key,
                                    mime_type="application/pdf", file_size=2048, **extra)
            db.add(item)
            db.flush()
            return item

        def attach(res, target_type, target_id, status="APPROVED"):
            db.add(ResourceUsage(resource_id=res.id, target_type=target_type, target_id=target_id, status=status))

        guide = resource("Hướng dẫn chủ đề", "DOCUMENT", "resources/1/guide.pdf")
        song = resource("Bài hát thú cưng", "AUDIO", "resources/1/song.mp3")
        clip = resource("Video con mèo", "VIDEO", "resources/1/cat.mp4")
        both = resource("Thẻ từ", "IMAGE", "resources/1/cards.png")
        pending = resource("Chờ duyệt", "DOCUMENT", "resources/1/pending.pdf")
        rejected = resource("Bị từ chối", "DOCUMENT", "resources/1/rejected.pdf", reject_status=True)
        foreign = resource("Của bài khác", "DOCUMENT", "resources/1/other.pdf")
        on_pending_word = resource("Từ chưa duyệt", "AUDIO", "resources/1/ga.mp3")

        attach(guide, "CATEGORY", category.id)
        attach(song, "LESSON", lesson.id)
        attach(clip, "VOCABULARY", cat.id)
        attach(both, "VOCABULARY", dog.id)
        attach(both, "VOCABULARY", cat.id)
        attach(pending, "LESSON", lesson.id, status="PENDING")
        attach(rejected, "LESSON", lesson.id)
        attach(foreign, "LESSON", other.id)
        attach(foreign, "VOCABULARY", red.id)
        attach(on_pending_word, "VOCABULARY", pending_word.id)
        db.commit()

        self.lesson_id, self.hidden_id = lesson.id, hidden.id
        self.cat_id, self.dog_id = cat.id, dog.id
        self.student = load_user(db, ids["student"])
        db.close()
        self.addCleanup(Session.kw["bind"].dispose)

        self.storage = SigningStorage()
        patch = mock.patch.object(controller, "student_lesson_resource_service",
                                  StudentLessonResourceService(storage=self.storage))
        patch.start()
        self.addCleanup(patch.stop)

        app = FastAPI()
        app.include_router(controller.student_lesson_router, prefix="/api")

        def override_db():
            session = Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.student
        self.client = TestClient(app)

    def test_lists_only_approved_resources_of_the_lesson(self):
        res = self.client.get(f"/api/student/lessons/{self.lesson_id}/resources")
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual(
            [(item["name"], item["scope"], item["vocabulary_ids"]) for item in data],
            [
                ("Hướng dẫn chủ đề", "CATEGORY", []),
                ("Bài hát thú cưng", "LESSON", []),
                ("Video con mèo", "VOCABULARY", [self.cat_id]),
                ("Thẻ từ", "VOCABULARY", sorted([self.cat_id, self.dog_id])),
            ],
        )
        guide = data[0]
        self.assertEqual((guide["resource_type"], guide["mime_type"], guide["file_size"]), ("DOCUMENT", "application/pdf", 2048))
        self.assertEqual(guide["url"], "https://minio.test/resources/1/guide.pdf?view")
        self.assertEqual(guide["download_url"], "https://minio.test/resources/1/guide.pdf?dl")
        # Tên khi tải về = tên học liệu + đuôi file gốc
        self.assertIn(("resources/1/guide.pdf", "Hướng dẫn chủ đề.pdf", True), self.storage.calls)

    def test_closed_or_missing_lesson_is_404(self):
        for lesson_id in (self.hidden_id, 999999):
            res = self.client.get(f"/api/student/lessons/{lesson_id}/resources")
            self.assertEqual(res.status_code, 404, res.text)

    def test_resource_that_cannot_be_signed_is_skipped(self):
        def flaky(object_key, *args):
            if object_key.endswith("song.mp3"):
                raise RuntimeError("minio down")
            return f"https://minio.test/{object_key}"

        self.storage.sign_url = flaky
        res = self.client.get(f"/api/student/lessons/{self.lesson_id}/resources")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn("Bài hát thú cưng", [item["name"] for item in res.json()["data"]])


if __name__ == "__main__":
    unittest.main()
