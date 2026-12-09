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
        self.assertEqual(set(data), {"stats", "users", "moderation", "attention", "activities", "generated_at"})
        self.assertTrue(data["generated_at"].endswith("Z"))

    def test_pending_counts_for_admin_bell(self):
        from app.models.expert_upgrade_request import ExpertUpgradeRequest
        from app.models.user import User

        user = User(full_name="Học sinh", email="hs@kidspeak.test", password="x")
        self.db.add(user)
        self.db.flush()
        self.db.add_all([
            ExpertUpgradeRequest(user_id=user.id, reason="r", status="pending"),
            ExpertUpgradeRequest(user_id=user.id, reason="r", status="rejected"),
        ])
        self.db.commit()
        self.assertEqual(self.service.pending_counts(self.db), {
            "pending_lessons": 1,                     # Trái cây
            "lessons_with_pending_vocabularies": 1,   # Con vật (đã duyệt, còn "chó" chờ duyệt)
            "pending_resource_requests": 0,
            "pending_upgrade_requests": 1,
            "failed_audio_vocabularies": 1,           # mèo
            "total": 4,
        })

    def test_user_stats_roles_monthly_signups_and_upgrades(self):
        from app.core.roles import ADMIN_ROLE_ID, EXPERT_ROLE_ID, STUDENT_ROLE_ID
        from app.models.expert_upgrade_request import ExpertUpgradeRequest
        from app.models.role import Role
        from app.models.user import User

        self.db.add_all([
            Role(id=ADMIN_ROLE_ID, name="ADMIN"),
            Role(id=STUDENT_ROLE_ID, name="STUDENT"),
            Role(id=EXPERT_ROLE_ID, name="EXPERT"),
        ])
        specs = [
            # (role, active, created_at UTC)
            (ADMIN_ROLE_ID, True, datetime(2025, 1, 1)),           # ngoài cửa sổ 6 tháng
            (EXPERT_ROLE_ID, True, datetime(2026, 7, 10)),
            (STUDENT_ROLE_ID, True, datetime(2026, 11, 30, 18, 0)),  # 01:00 ngày 1/12 giờ VN → tháng 12
            (STUDENT_ROLE_ID, True, datetime(2026, 12, 3)),
            (STUDENT_ROLE_ID, False, datetime(2026, 6, 30, 16, 0)),  # 23:00 ngày 30/6 giờ VN → ngoài cửa sổ
        ]
        users = []
        for index, (role_id, active, created_at) in enumerate(specs):
            user = User(full_name=f"Người {index}", email=f"u{index}@kidspeak.test", password="x",
                        role_id=role_id, is_active=active, created_at=created_at, updated_at=created_at)
            self.db.add(user)
            users.append(user)
        self.db.flush()
        self.db.add_all([
            ExpertUpgradeRequest(user_id=users[2].id, reason="r", status="pending", submitted_at=datetime(2026, 12, 4)),
            ExpertUpgradeRequest(user_id=users[3].id, reason="r", status="rejected", submitted_at=datetime(2026, 12, 5)),
        ])
        self.db.commit()

        data = self.service.user_stats(self.db, now=datetime(2026, 12, 9, 3, 0))
        self.assertEqual(data["total"], 5)
        self.assertEqual(data["active"], 4)
        self.assertEqual(data["by_role"], {"STUDENT": 3, "EXPERT": 1, "ADMIN": 1, "OTHER": 0})
        self.assertEqual(
            data["monthly_signups"],
            [{"month": m, "count": c} for m, c in [
                ("2026-07", 1), ("2026-08", 0), ("2026-09", 0), ("2026-10", 0), ("2026-11", 0), ("2026-12", 2),
            ]],
        )
        self.assertEqual(data["pending_upgrade_requests"], 1)
        self.assertEqual([r["status"] for r in data["recent_upgrade_requests"]], ["rejected", "pending"])
        self.assertEqual(data["recent_upgrade_requests"][0]["submitted_at"], "2026-12-05T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
