"""Chấm phát âm thật: backend gọi AI service, lưu practice_details, cập nhật tiến độ.

AI service được giả lập bằng httpx.MockTransport (không cần chạy model).
Chạy: venv\\Scripts\\python -m unittest tests.test_student_pronunciation_api   (trong thư mục backend)
"""
import unittest
from datetime import datetime, timedelta

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller.student_pronunciation_controller import student_pronunciation_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.lesson import Lesson
from app.models.practice_detail import PracticeDetail
from app.models.practice_session import PracticeSession
from app.models.student_topic_progress import StudentTopicProgress
from app.models.vocabulary import Vocabulary
from app.service.pronunciation_scoring_service import AIScoringClient, pronunciation_scoring_service
from tests.chat_fixtures import load_user, make_session_factory, seed_users


def ai_result(word: str, heard: str, wrong_tone_index: int | None = None, score: int = 100):
    """Kết quả giống scoring_engine của AI service cho từ 'con mèo'."""
    parts = {"con": ("c", "on", "ngang"), "mèo": ("m", "eo", "huyen")}
    theo_tu = []
    for index, syllable in enumerate(word.split()):
        initial, rhyme, tone = parts[syllable]
        tone_wrong = index == wrong_tone_index
        theo_tu.append({
            "tu_chuan": syllable, "tu_doc": heard.split()[index] if heard else "",
            "am_dau_chuan": initial, "am_dau_doc": initial if heard else "",
            "van_chuan": rhyme, "van_doc": rhyme if heard else "",
            "thanh_chuan": tone, "thanh_doc": "ngang" if tone_wrong else tone,
            "loi_am_dau": not heard, "loi_van": not heard, "loi_thanh_dieu": tone_wrong or not heard,
        })
    return {
        "van_ban_nhan_dien": heard, "tu_chuan": word, "diem": score, "diem_tin_cay": 0.91,
        "loi_am_dau": not heard, "loi_van": not heard, "loi_thanh_dieu": wrong_tone_index is not None or not heard,
        "chi_tiet": {"theo_tu": theo_tu},
    }


class StudentPronunciationApiTests(unittest.TestCase):
    def setUp(self):
        Session = make_session_factory()
        db = Session()
        self.ids = seed_users(db)
        lesson = Lesson(creator_id=self.ids["expert"], title="Con vật", level="BEGINNER",
                        approval_status="approved", is_active=True)
        hidden = Lesson(creator_id=self.ids["expert"], title="Chưa mở", level="BEGINNER",
                        approval_status="pending", is_active=False)
        db.add_all([lesson, hidden])
        db.flush()
        self.word = Vocabulary(lesson_id=lesson.id, word="con mèo", approval_status="approved")
        self.pending_word = Vocabulary(lesson_id=lesson.id, word="con chó", approval_status="pending")
        self.hidden_word = Vocabulary(lesson_id=hidden.id, word="con gà", approval_status="approved")
        db.add_all([self.word, self.pending_word, self.hidden_word])
        db.commit()
        self.lesson_id = lesson.id
        self.word_id, self.pending_id, self.hidden_id = self.word.id, self.pending_word.id, self.hidden_word.id
        self.users = {key: load_user(db, uid) for key, uid in self.ids.items()}
        db.close()
        self.Session = Session
        self.addCleanup(Session.kw["bind"].dispose)

        # AI service giả: trả kết quả theo self.ai_response, ghi lại request
        self.ai_requests = []
        self.ai_response = (200, ai_result("con mèo", "con mèo"))

        def handler(request: httpx.Request):
            self.ai_requests.append(request)
            status, body = self.ai_response
            if isinstance(body, Exception):
                raise body
            return httpx.Response(status, json=body)

        original = pronunciation_scoring_service.ai_client
        pronunciation_scoring_service.ai_client = AIScoringClient(
            base_url="http://ai.test", transport=httpx.MockTransport(handler)
        )
        self.addCleanup(setattr, pronunciation_scoring_service, "ai_client", original)

        app = FastAPI()
        app.include_router(student_pronunciation_router, prefix="/api")

        def override_db():
            session = Session()
            try:
                yield session
            finally:
                session.close()

        self.current = self.users["student"]
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)

    def score(self, vocab_id=None, data=b"fake-webm-bytes", content_type="audio/webm"):
        return self.client.post(
            f"/api/student/pronunciation/{vocab_id or self.word_id}/score",
            files={"file": ("rec.webm", data, content_type)},
        )

    def details(self):
        db = self.Session()
        try:
            return db.query(PracticeDetail).order_by(PracticeDetail.id).all()
        finally:
            db.close()

    # ── Luồng chính ──────────────────────────────────────────────────────────
    def test_correct_reading_is_scored_saved_and_updates_progress(self):
        response = self.score()
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()["data"]
        self.assertEqual(body["overall"], 100)
        self.assertEqual({c["key"]: c["score"] for c in body["components"]}, {"initial": 100, "final": 100, "tone": 100})
        self.assertEqual(body["transcription"], "con mèo")
        self.assertEqual(body["stats"]["attempts"], 1)
        self.assertTrue(body["stats"]["completed"])

        # Backend gửi đúng từ chuẩn + file sang AI service
        sent = self.ai_requests[0]
        self.assertEqual(str(sent.url), "http://ai.test/score")
        self.assertIn("con mèo".encode(), sent.content)
        self.assertIn(b"fake-webm-bytes", sent.content)

        [detail] = self.details()
        self.assertEqual(detail.overall_score, 100)
        self.assertEqual((detail.initial_consonant_score, detail.final_consonant_score, detail.tone_score), (100, 100, 100))
        self.assertEqual(detail.ai_transcription, "con mèo")
        self.assertIsNone(detail.recording_url)  # không lưu giọng của trẻ

        db = self.Session()
        try:
            progress = db.query(StudentTopicProgress).filter_by(student_id=self.ids["student"], lesson_id=self.lesson_id).one()
            self.assertEqual(progress.completed_words, 1)
        finally:
            db.close()

    def test_low_score_streak_notifies_teacher_once_per_day(self):
        from app.models.notification import Notification

        def help_notes():
            db = self.Session()
            try:
                return db.query(Notification).filter_by(user_id=self.ids["expert"], type="student_needs_help").all()
            finally:
                db.close()

        self.ai_response = (200, ai_result("con mèo", "con meo", wrong_tone_index=1, score=20))
        self.score()
        self.score()
        self.assertEqual(help_notes(), [])  # mới 2 lượt thấp
        self.score()
        [note] = help_notes()
        self.assertEqual(note.title, "Học sinh An cần được hỗ trợ")
        self.assertEqual(note.url, f"/expert/students/{self.ids['student']}/learning-paths")
        self.score()
        self.assertEqual(len(help_notes()), 1)  # không báo lặp trong 24 giờ

    def test_wrong_tone_gives_component_scores_and_feedback(self):
        self.ai_response = (200, ai_result("con mèo", "con meo", wrong_tone_index=1, score=70))
        body = self.score().json()["data"]
        self.assertEqual(body["overall"], 70)
        components = {c["key"]: c["score"] for c in body["components"]}
        self.assertEqual(components, {"initial": 100, "final": 100, "tone": 50})
        self.assertFalse(body["syllables"][1]["tone_ok"])
        self.assertIn("thanh huyền", body["improvement"])
        self.assertIn("âm đầu", body["strengths"])

    def test_constrained_ai_component_scores_are_averaged(self):
        body = ai_result("con mèo", "con meo", wrong_tone_index=1, score=72)
        body["phuong_phap"] = "rang_buoc_ctc"
        for item, (s_dau, s_van, s_thanh) in zip(body["chi_tiet"]["theo_tu"], [(100, 90, 100), (80, 100, 30)]):
            item.update({"diem_am_dau": s_dau, "diem_van": s_van, "diem_thanh": s_thanh})
        self.ai_response = (200, body)
        result = self.score().json()["data"]
        self.assertEqual({c["key"]: c["score"] for c in result["components"]}, {"initial": 90, "final": 95, "tone": 65})
        self.assertEqual(result["syllables"][1]["tone_score"], 30)
        [detail] = self.details()
        self.assertEqual(detail.tone_score, 65)

    def test_silence_scores_zero_with_retry_advice(self):
        self.ai_response = (200, ai_result("con mèo", "", score=0))
        body = self.score().json()["data"]
        self.assertEqual(body["overall"], 0)
        self.assertIn("chưa nghe rõ", body["classification"])
        self.assertEqual(len(self.details()), 1)  # vẫn là một lượt luyện

    def test_attempts_close_together_share_a_session(self):
        self.score()
        self.score()
        db = self.Session()
        try:
            sessions = db.query(PracticeSession).all()
            self.assertEqual(len(sessions), 1)
            # Lượt sau cách quá lâu → buổi luyện mới
            sessions[0].ended_at = datetime.utcnow() - timedelta(hours=2)
            db.commit()
        finally:
            db.close()
        body = self.score().json()["data"]
        self.assertEqual(body["stats"]["attempts"], 3)
        db = self.Session()
        try:
            self.assertEqual(db.query(PracticeSession).count(), 2)
        finally:
            db.close()

    def test_stats_endpoint(self):
        self.ai_response = (200, ai_result("con mèo", "con meo", wrong_tone_index=1, score=40))
        self.score()
        self.ai_response = (200, ai_result("con mèo", "con mèo"))
        self.score()
        stats = self.client.get(f"/api/student/pronunciation/{self.word_id}/stats").json()["data"]
        self.assertEqual(stats["attempts"], 2)
        self.assertEqual(stats["best_score"], 100)
        self.assertEqual(stats["latest_score"], 100)
        self.assertEqual([h["score"] for h in stats["history"]], [100, 40])
        self.assertEqual(stats["history"][1]["label"], "Cần luyện thêm")

    # ── Lỗi ──────────────────────────────────────────────────────────────────
    def test_ai_service_down_returns_503_and_saves_nothing(self):
        self.ai_response = (200, httpx.ConnectError("refused"))
        response = self.score()
        self.assertEqual(response.status_code, 503)
        self.assertIn("AI service", response.json()["detail"])
        self.assertEqual(self.details(), [])

    def test_bad_recording_reported_by_ai_returns_400(self):
        self.ai_response = (400, {"detail": "Bản ghi quá ngắn, con đọc lại nhé."})
        response = self.score()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Bản ghi quá ngắn, con đọc lại nhé.")
        self.assertEqual(self.details(), [])

    def test_ai_internal_error_returns_502(self):
        self.ai_response = (500, {"detail": "boom"})
        self.assertEqual(self.score().status_code, 502)

    def test_only_open_vocabulary_can_be_scored(self):
        self.assertEqual(self.score(self.pending_id).status_code, 404)
        self.assertEqual(self.score(self.hidden_id).status_code, 404)
        self.assertEqual(self.score(999999).status_code, 404)
        self.assertEqual(self.ai_requests, [])

    def test_input_validation(self):
        self.assertEqual(self.score(data=b"").status_code, 400)
        self.assertEqual(self.score(content_type="text/plain").status_code, 415)
        self.assertEqual(self.ai_requests, [])

    def test_only_students(self):
        self.current = self.users["expert"]
        self.assertEqual(self.score().status_code, 403)


if __name__ == "__main__":
    unittest.main()
