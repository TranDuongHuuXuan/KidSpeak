"""Test AdminSummaryService trên SQLite in-memory.

Chạy: venv\\Scripts\\python -m unittest tests.test_admin_summary_service   (trong thư mục backend)
"""
import unittest
from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  — đăng ký mọi model vào Base.metadata
from app.core.database import Base
from app.models.lesson import Lesson
from app.models.vocabulary import Vocabulary
from app.service.admin_summary_service import AdminSummaryService

T0 = datetime(2026, 12, 1, 1, 0, 0)  # UTC


class AdminSummaryServiceTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        self.service = AdminSummaryService()

        def lesson(title, status, minutes, approved_minutes=None):
            item = Lesson(
                title=title,
                approval_status=status,
                created_at=T0 + timedelta(minutes=minutes),
                updated_at=T0 + timedelta(minutes=minutes),
                approved_at=(T0 + timedelta(minutes=approved_minutes)) if approved_minutes else None,
            )
            self.db.add(item)
            self.db.flush()
            return item

        def vocab(lesson_obj, word, approval, spelling, normal, minutes, audio_minutes=None,
                  error=None):
            aggregate = "ready" if spelling == normal == "ready" else (
                "failed" if "failed" in (spelling, normal) else "pending"
            )
            self.db.add(Vocabulary(
                lesson_id=lesson_obj.id, word=word, approval_status=approval,
                spelling_audio_status=spelling, normal_audio_status=normal,
                audio_status=aggregate, audio_error=error,
                created_at=T0 + timedelta(minutes=minutes),
                audio_generated_at=(T0 + timedelta(minutes=audio_minutes)) if audio_minutes else None,
            ))

        animals = lesson("Con vật", "approved", 0, approved_minutes=10)
        fruits = lesson("Trái cây", "pending", 20)
        lesson("Màu sắc", "rejected", 30)

        vocab(animals, "cá", "approved", "ready", "ready", 1, audio_minutes=11)
        vocab(animals, "mèo", "approved", "failed", "ready", 2, audio_minutes=12,
              error="spelling: Google TTS 429")
        vocab(animals, "chó", "pending", "pending", "pending", 40)
        vocab(fruits, "táo", "pending", "pending", "pending", 21)
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def test_stats(self):
        stats = self.service.stats(self.db)
        self.assertEqual(stats["total_lessons"], 3)
        self.assertEqual(stats["total_vocabularies"], 4)
        self.assertEqual(stats["pending_lessons"], 1)
        self.assertEqual(stats["pending_vocabularies"], 2)
        self.assertEqual(stats["failed_audio_vocabularies"], 1)
        self.assertEqual(
            stats["lesson_approval"], {"pending": 1, "approved": 1, "rejected": 1}
        )

    def test_approved_lesson_with_pending_vocab_is_flagged(self):
        flagged = self.service.approved_lessons_with_pending_vocab(self.db)
        self.assertEqual(
            flagged, [{"lesson_id": 1, "title": "Con vật", "pending_vocabulary_count": 1}]
        )

    def test_attention_lists_failed_first_and_skips_ready(self):
        items, total = self.service.attention_vocabularies(self.db, limit=10)
        self.assertEqual(total, 3)
        self.assertEqual([item["word"] for item in items], ["mèo", "chó", "táo"])
        self.assertEqual(items[0]["audio_error"], "spelling: Google TTS 429")
        self.assertEqual(items[0]["lesson_title"], "Con vật")

    def test_attention_limit_keeps_total(self):
        items, total = self.service.attention_vocabularies(self.db, limit=1)
        self.assertEqual(len(items), 1)
        self.assertEqual(total, 3)

    def test_recent_activities_sorted_desc_with_utc_suffix(self):
        activities = self.service.recent_activities(self.db, limit=5)
        self.assertEqual(len(activities), 5)
        self.assertEqual(activities[0]["type"], "vocabulary_created")  # "chó" phút 40
        self.assertEqual(activities[0]["at"], "2026-12-01T01:40:00Z")
        times = [item["at"] for item in activities]
        self.assertEqual(times, sorted(times, reverse=True))
        types = {item["type"] for item in self.service.recent_activities(self.db, limit=50)}
        self.assertEqual(
            types,
            {"lesson_created", "lesson_approved", "vocabulary_created", "audio_generated"},
        )

    def test_summary_shape(self):
        data = self.service.summary(self.db)
        self.assertEqual(set(data), {"stats", "moderation", "attention", "activities", "generated_at"})
        self.assertTrue(data["generated_at"].endswith("Z"))


if __name__ == "__main__":
    unittest.main()
