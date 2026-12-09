"""Thông báo cho giảng viên (chuông "Hoạt động gần đây" trên header Expert).

Chạy: venv\\Scripts\\python -m unittest tests.test_expert_notifications   (trong thư mục backend)
"""
import unittest

from app.models.lesson import Lesson
from app.models.notification import Notification
from app.models.vocabulary import Vocabulary
from app.service.admin_lesson_service import AdminLessonService
from app.service.tts_service import TTSService
from tests.chat_fixtures import load_user, make_session_factory, seed_users
from tests.learning_resource_fixtures import ResourceApiTestMixin


def notes_for(db, user_id):
    return db.query(Notification).filter_by(user_id=user_id).order_by(Notification.id).all()


class LessonReviewNotificationTests(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        self.addCleanup(self.Session.kw["bind"].dispose)
        self.db = self.Session()
        self.addCleanup(self.db.close)
        self.ids = seed_users(self.db)
        self.admin = load_user(self.db, self.ids["admin"])
        self.lesson = Lesson(creator_id=self.ids["expert"], title="Con vật", level="BEGINNER", approval_status="pending")
        self.db.add(self.lesson)
        self.db.flush()
        self.vocab = Vocabulary(lesson_id=self.lesson.id, word="mèo", approval_status="pending")
        self.db.add(self.vocab)
        self.db.commit()
        self.service = AdminLessonService()

    def test_approve_notifies_creator(self):
        self.service.approve_no_tts(self.db, self.lesson.id, self.admin)
        [note] = notes_for(self.db, self.ids["expert"])
        self.assertEqual((note.title, note.type), ("Bài học đã được duyệt", "lesson_review"))
        self.assertIn("“Con vật”", note.content)
        self.assertEqual(note.url, f"/expert/lessons/{self.lesson.id}/vocabularies")
        self.assertFalse(note.is_read)

    def test_reject_lesson_and_vocabulary_include_reason(self):
        self.service.reject(self.db, self.lesson.id, "  Thiếu hình minh họa ", self.admin)
        self.service.reject_vocabulary(self.db, self.lesson.id, self.vocab.id, "Sai chính tả")
        lesson_note, vocab_note = notes_for(self.db, self.ids["expert"])
        self.assertEqual(lesson_note.title, "Bài học bị từ chối")
        self.assertIn("Lý do: Thiếu hình minh họa.", lesson_note.content)
        self.assertEqual(vocab_note.title, "Từ vựng bị từ chối")
        self.assertIn("“mèo”", vocab_note.content)
        self.assertIn("Sai chính tả", vocab_note.content)
        self.assertEqual(notes_for(self.db, self.ids["admin"]), [])

    def test_failed_audio_summary(self):
        tts = TTSService()
        words = ["mèo", "chó", "gà", "vịt", "cá", "heo", "bò"]
        tts._notify_failed_audio(self.db, self.lesson.id, words)
        [note] = notes_for(self.db, self.ids["expert"])
        self.assertEqual((note.title, note.type), ("Tạo audio thất bại", "audio_failed"))
        self.assertIn("7 từ trong bài “Con vật”", note.content)
        self.assertIn("và 2 từ khác", note.content)
        tts._notify_failed_audio(self.db, self.lesson.id, [])
        self.assertEqual(len(notes_for(self.db, self.ids["expert"])), 1)


class ResourceReviewNotificationTests(ResourceApiTestMixin, unittest.TestCase):
    BASE = "/api/admin/resource-requests"

    def expert_notes(self):
        db = self.Session()
        try:
            return notes_for(db, self.ids["expert"])
        finally:
            db.close()

    def test_approve_and_reject_notify_resource_owner(self):
        usage_id = self.data["usages"]["cat_pending"]
        self.assertEqual(self.as_user("admin").post(f"{self.BASE}/{usage_id}/approve").status_code, 200)
        [approved] = self.expert_notes()
        self.assertEqual((approved.title, approved.url), ("Học liệu đã được duyệt", "/expert/resources"))
        self.assertIn("“Ảnh mèo”", approved.content)

    def test_reject_notifies_with_reason(self):
        usage_id = self.data["usages"]["cat_pending"]
        response = self.as_user("admin").post(f"{self.BASE}/{usage_id}/reject", json={"reason": "Ảnh bị mờ"})
        self.assertEqual(response.status_code, 200, response.text)
        [rejected] = self.expert_notes()
        self.assertEqual(rejected.title, "Học liệu bị từ chối")
        self.assertIn("Lý do: Ảnh bị mờ.", rejected.content)


if __name__ == "__main__":
    unittest.main()
