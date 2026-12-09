"""Dữ liệu và app test dùng chung cho Kho học liệu (Expert) và Duyệt học liệu (Admin)."""
import io
import zipfile
from datetime import datetime, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.controller.admin_resource_review_controller import admin_resource_review_router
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
        self.deleted = []
        self.fail_put = False

    def put_bytes(self, object_key, data, content_type, metadata):
        from app.service.media_storage_service import MediaStorageError

        if self.fail_put:
            raise MediaStorageError("simulated outage")
        self.objects[object_key] = {"data": data, "content_type": content_type}

    def sign_url(self, object_key, *_args, **_kwargs):
        return f"https://minio.test/{object_key}"

    def delete_file(self, object_key):
        self.deleted.append(object_key)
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


def seed_resources(db, ids) -> dict:
    """Chủ đề, bài học, từ vựng và học liệu mẫu của 'expert' (một học liệu của 'expert2')."""
    expert = ids["expert"]
    # Danh mục riêng của 'expert' (không có danh mục dùng chung giữa các Expert)
    animals = LessonCategory(name="Động vật", expert_id=expert)
    colors = LessonCategory(name="Màu sắc", expert_id=expert)
    family = LessonCategory(name="Gia đình", expert_id=expert)
    db.add_all([animals, colors, family])
    db.flush()
    pets = Lesson(category_id=animals.id, creator_id=expert, title="Thú cưng")
    rainbow = Lesson(category_id=colors.id, creator_id=expert, title="Cầu vồng")
    db.add_all([pets, rainbow])
    db.flush()
    cat = Vocabulary(lesson_id=pets.id, word="Cat", pronunciation="/kæt/")
    dog = Vocabulary(lesson_id=pets.id, word="Dog")
    red = Vocabulary(lesson_id=rainbow.id, word="Red")
    db.add_all([cat, dog, red])
    db.flush()

    def resource(name, rtype, key, **extra):
        item = LearningResource(
            expert_id=extra.pop("expert_id", expert), name=name, resource_type=rtype,
            object_key=key, mime_type="image/png", file_size=100, **extra,
        )
        db.add(item)
        db.flush()
        return item

    now = datetime.utcnow()
    cat_image = resource("Ảnh mèo", "IMAGE", "k/1.png")
    rainbow_image = resource("Ảnh cầu vồng", "IMAGE", "k/2.png")
    unused_image = resource("Ảnh chưa dùng", "IMAGE", "k/3.png")
    rejected_image = resource("Ảnh bị từ chối", "IMAGE", "k/4.png", reject_status=True, reject_reason="Mờ")
    song = resource("Bài hát", "AUDIO", "k/7.mp3")
    document = resource("Giáo án", "DOCUMENT", "k/5.pdf")
    other = resource("Ảnh của expert khác", "IMAGE", "k/6.png", expert_id=ids["expert2"])

    usages = {
        "cat_pending": ResourceUsage(resource_id=cat_image.id, target_type="VOCABULARY", target_id=cat.id,
                                     status="PENDING", submitted_at=now - timedelta(hours=3)),
        "rainbow_approved": ResourceUsage(resource_id=rainbow_image.id, target_type="LESSON", target_id=rainbow.id,
                                          status="APPROVED", submitted_at=now - timedelta(hours=1)),
        "colors_rejected": ResourceUsage(resource_id=rejected_image.id, target_type="CATEGORY", target_id=colors.id,
                                         status="REJECTED", reject_reason="Mờ", submitted_at=now - timedelta(minutes=30)),
        "song_pending": ResourceUsage(resource_id=song.id, target_type="CATEGORY", target_id=family.id,
                                      status="PENDING", submitted_at=now - timedelta(hours=2)),
        "other_pending": ResourceUsage(resource_id=other.id, target_type="CATEGORY", target_id=animals.id,
                                       status="PENDING", submitted_at=now - timedelta(hours=5)),
    }
    db.add_all(usages.values())
    db.commit()
    return {
        "categories": {"animals": animals.id, "colors": colors.id, "family": family.id},
        "lessons": {"pets": pets.id, "rainbow": rainbow.id},
        "vocab": {"cat": cat.id, "dog": dog.id, "red": red.id},
        "resources": {
            "cat_image": cat_image.id, "rainbow_image": rainbow_image.id, "unused_image": unused_image.id,
            "rejected_image": rejected_image.id, "song": song.id, "document": document.id, "other": other.id,
        },
        "usages": {key: usage.id for key, usage in usages.items()},
    }


class ResourceApiTestMixin:
    """setUp chung: SQLite + storage giả + app chỉ gồm 2 router học liệu."""

    def setUp(self):
        Session = make_session_factory()
        self.Session = Session
        db = Session()
        self.ids = seed_users(db)
        self.data = seed_resources(db, self.ids)
        self.users = {key: load_user(db, user_id) for key, user_id in self.ids.items()}
        db.close()
        self.current = None

        self.storage = FakeResourceStorage()
        original_storage = learning_resource_service.storage
        learning_resource_service.storage = self.storage
        self.addCleanup(setattr, learning_resource_service, "storage", original_storage)

        app = FastAPI()
        app.include_router(learning_resource_router, prefix="/api")
        app.include_router(admin_resource_review_router, prefix="/api")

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
