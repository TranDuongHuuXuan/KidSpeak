"""Học thử cho khách: /api/guest/* và lưu tiến độ học thử /api/student/guest-progress/import.

AI service được giả lập bằng httpx.MockTransport.
Chạy: venv\\Scripts\\python -m unittest tests.test_guest_learning   (trong thư mục backend)
"""
import unittest
from unittest import mock

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller.guest_learning_controller import guest_learning_router, guest_progress_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.vocabulary import Vocabulary
from app.service import guest_learning_service as svc
from app.service.pronunciation_scoring_service import AIScoringClient, pronunciation_scoring_service
from tests.chat_fixtures import load_user, make_session_factory, seed_users
from tests.test_student_pronunciation_api import ai_result

NOW = 1_800_000_000


class GuestLearningApiTests(unittest.TestCase):
    def setUp(self):
        Session = make_session_factory()
        db = Session()
        self.ids = seed_users(db)
        category = LessonCategory(name="Thế giới xung quanh", order=1)
        db.add(category)
        db.flush()
        self.lesson_ids = []
        self.word_ids = {}
        # 4 bài mở (bài 1 có 7 từ), 1 bài chưa duyệt, 1 bài không có từ đã duyệt
        for index in range(4):
            lesson = Lesson(creator_id=self.ids["expert"], category_id=category.id, title=f"Bài {index + 1}",
                            order=index, approval_status="approved", is_active=True)
            db.add(lesson)
            db.flush()
            self.lesson_ids.append(lesson.id)
            count = 7 if index == 0 else 2
            for order in range(count):
                vocab = Vocabulary(lesson_id=lesson.id, word="con mèo", order=order, approval_status="approved")
                db.add(vocab)
                db.flush()
                self.word_ids.setdefault(lesson.id, []).append(vocab.id)
        pending = Lesson(creator_id=self.ids["expert"], category_id=category.id, title="Chưa duyệt", order=0,
                         approval_status="pending", is_active=False)
        empty = Lesson(creator_id=self.ids["expert"], category_id=category.id, title="Chưa có từ", order=0,
                       approval_status="approved", is_active=True)
        db.add_all([pending, empty])
        db.flush()
        db.add(Vocabulary(lesson_id=empty.id, word="con gà", approval_status="pending"))
        db.commit()
        self.student = load_user(db, self.ids["student"])
        db.close()
        self.Session = Session
        self.addCleanup(Session.kw["bind"].dispose)

        self.ai_calls = 0
        self.ai_response = (200, ai_result("con mèo", "con mèo", score=88))

        def handler(request):
            self.ai_calls += 1
            status, body = self.ai_response
            return httpx.Response(status, json=body)

        original = pronunciation_scoring_service.ai_client
        pronunciation_scoring_service.ai_client = AIScoringClient(
            base_url="http://ai.test", transport=httpx.MockTransport(handler))
        self.addCleanup(setattr, pronunciation_scoring_service, "ai_client", original)
        svc.guest_score_limiter.reset()
        patch = mock.patch.object(svc, "_now_ts", lambda: NOW)
        patch.start()
        self.addCleanup(patch.stop)

        app = FastAPI()
        app.include_router(guest_learning_router, prefix="/api")
        app.include_router(guest_progress_router, prefix="/api")

        def override_db():
            session = Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.student
        self.client = TestClient(app)

    def score(self, vocab_id, data=b"fake-webm"):
        return self.client.post(f"/api/guest/pronunciation/{vocab_id}/score",
                                files={"file": ("rec.webm", data, "audio/webm")})

    # ── Nội dung ────────────────────────────────────────────────────────────
    def test_topics_open_first_three_and_lock_the_rest(self):
        res = self.client.get("/api/guest/topics")
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        topics = data["topics"]
        self.assertEqual([t["id"] for t in topics], self.lesson_ids)  # bỏ bài chưa duyệt / chưa có từ
        self.assertEqual([t["free"] for t in topics], [True, True, True, False])
        self.assertEqual((topics[0]["word_count"], topics[0]["free_word_count"]), (7, 5))
        self.assertEqual(topics[3]["free_word_count"], 0)
        self.assertEqual(data["quota"], {"limit": 15, "remaining": 15})

    def test_topic_detail_shows_five_words_with_syllables(self):
        res = self.client.get(f"/api/guest/topics/{self.lesson_ids[0]}")
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual([w["id"] for w in data["words"]], self.word_ids[self.lesson_ids[0]][:5])
        self.assertEqual(data["locked_word_count"], 2)
        syllable = data["words"][0]["syllables"][1]
        self.assertEqual((syllable["initial"], syllable["tone"]), ("m", "huyen"))

    def test_locked_and_unknown_topics(self):
        locked = self.client.get(f"/api/guest/topics/{self.lesson_ids[3]}")
        self.assertEqual(locked.status_code, 403)
        self.assertEqual(locked.json()["code"], "TOPIC_LOCKED")
        self.assertEqual(self.client.get("/api/guest/topics/99999").json()["code"], "TOPIC_NOT_FOUND")

    # ── Chấm điểm ───────────────────────────────────────────────────────────
    def test_score_returns_ai_result_receipt_and_saves_nothing(self):
        vocab_id = self.word_ids[self.lesson_ids[0]][0]
        res = self.score(vocab_id)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual(data["overall"], 88)
        self.assertEqual([c["key"] for c in data["components"]], ["initial", "final", "tone"])
        self.assertEqual(data["quota"]["remaining"], 14)
        receipt = svc.read_receipt(data["receipt"], NOW)
        self.assertEqual((receipt["vocabulary_id"], receipt["overall"]), (vocab_id, 88))
        db = self.Session()
        self.assertEqual(db.query(PracticeDetail).count(), 0)
        db.close()

    def test_only_trial_words_can_be_scored(self):
        sixth_word = self.word_ids[self.lesson_ids[0]][5]
        locked_topic_word = self.word_ids[self.lesson_ids[3]][0]
        for vocab_id in (sixth_word, locked_topic_word, 99999):
            res = self.score(vocab_id)
            self.assertEqual(res.status_code, 404)
            self.assertEqual(res.json()["code"], "WORD_NOT_AVAILABLE")
        self.assertEqual(self.ai_calls, 0)

    def test_daily_quota_and_failed_scoring_does_not_use_a_turn(self):
        vocab_id = self.word_ids[self.lesson_ids[0]][0]
        self.ai_response = (503, {"detail": "loading"})
        self.assertEqual(self.score(vocab_id).json()["code"], "SCORING_FAILED")
        self.ai_response = (200, ai_result("con mèo", "con mèo"))
        for _ in range(15):
            self.assertEqual(self.score(vocab_id).status_code, 200)
        res = self.score(vocab_id)
        self.assertEqual(res.status_code, 429)
        self.assertEqual(res.json()["code"], "GUEST_QUOTA_EXCEEDED")
        self.assertIn("Retry-After", res.headers)
        self.assertEqual(self.ai_calls, 16)

    def test_empty_recording_rejected(self):
        res = self.score(self.word_ids[self.lesson_ids[0]][0], data=b"")
        self.assertEqual(res.status_code, 400)

    # ── Lưu tiến độ học thử ────────────────────────────────────────────────
    def test_receipt_signature_and_age(self):
        receipt = svc.make_receipt(5, 90, {"initial": 100, "final": 80, "tone": 90}, NOW)
        self.assertIsNotNone(svc.read_receipt(receipt, NOW))
        payload, signature = receipt.split(".")
        forged = svc._b64(b'{"v":5,"s":100,"i":100,"f":100,"t":100,"at":1800000000}')
        self.assertIsNone(svc.read_receipt(f"{forged}.{signature}", NOW))
        self.assertIsNone(svc.read_receipt(receipt, NOW + 31 * 24 * 3600))
        self.assertIsNone(svc.read_receipt("rac", NOW))

    def test_import_saves_best_result_per_word_and_skips_practiced_words(self):
        first, second, third = self.word_ids[self.lesson_ids[0]][:3]
        parts = {"initial": 90, "final": 80, "tone": 70}
        receipts = [
            svc.make_receipt(first, 60, parts, NOW - 100),
            svc.make_receipt(first, 85, parts, NOW - 50),
            svc.make_receipt(second, 70, parts, NOW - 40),
            svc.make_receipt(third, 95, parts, NOW - 30),
            "biên-nhận-giả",
        ]
        # Học sinh đã tự luyện từ thứ ba → không chép đè
        db = self.Session()
        session = PracticeSession(user_id=self.ids["student"])
        db.add(session)
        db.flush()
        db.add(PracticeDetail(session_id=session.id, vocabulary_id=third, overall_score=40.0))
        db.commit()
        db.close()

        res = self.client.post("/api/student/guest-progress/import", json={"receipts": receipts})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["data"]["imported"], 2)

        db = self.Session()
        rows = {d.vocabulary_id: d.overall_score for d in db.query(PracticeDetail).all()}
        db.close()
        self.assertEqual(rows, {first: 85.0, second: 70.0, third: 40.0})

        # Gửi lại lần nữa không tạo bản sao
        again = self.client.post("/api/student/guest-progress/import", json={"receipts": receipts})
        self.assertEqual(again.json()["data"]["imported"], 0)


if __name__ == "__main__":
    unittest.main()
