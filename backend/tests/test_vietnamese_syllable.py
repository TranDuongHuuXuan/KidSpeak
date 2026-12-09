"""Tách tiếng Việt (âm đầu + vần + thanh) cho phần hướng dẫn phát âm.

Chạy: venv\\Scripts\\python -m unittest tests.test_vietnamese_syllable   (trong thư mục backend)
"""
import unittest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.controller.vocabulary_controller import vocabulary_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.lesson import Lesson
from app.models.lesson_category import LessonCategory
from app.models.vocabulary import Vocabulary
from app.utils.vietnamese_syllable import analysis_warnings, analyze_word, spell_word_steps
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class SyllableSplitTests(unittest.TestCase):
    def one(self, word):
        result = analyze_word(word)
        self.assertEqual(len(result), 1)
        return result[0]

    def test_initial_rhyme_tone(self):
        item = self.one("mèo")
        self.assertEqual(
            (item["initial"], item["initial_name"], item["rhyme"], item["base"], item["tone"], item["tone_name"]),
            ("m", "mờ", "eo", "meo", "huyen", "huyền"),
        )
        self.assertEqual(item["spelling"], ["mờ", "eo", "meo", "huyền", "mèo"])

    def test_multi_letter_initials(self):
        cases = {"nghé": "ngh", "nhà": "nh", "khế": "kh", "phở": "ph", "thỏ": "th", "trâu": "tr", "quả": "qu"}
        for word, initial in cases.items():
            with self.subTest(word=word):
                self.assertEqual(self.one(word)["initial"], initial)

    def test_all_six_tones(self):
        cases = {"ma": "ngang", "mà": "huyen", "má": "sac", "mả": "hoi", "mã": "nga", "mạ": "nang"}
        for word, tone in cases.items():
            with self.subTest(word=word):
                self.assertEqual(self.one(word)["tone"], tone)
        self.assertEqual(self.one("ma")["spelling"], ["mờ", "a", "ma"])

    def test_stop_coda_keeps_tone_in_rhyme(self):
        # Vần kết thúc bằng c/ch/p/t: đánh vần "hờ, ọc, học" (không đọc tách thanh)
        self.assertEqual(spell_word_steps("học"), ["hờ", "ọc", "học"])
        self.assertEqual(spell_word_steps("ếch"), ["ê", "chờ", "ếch"])

    def test_no_initial(self):
        item = self.one("ăn")
        self.assertEqual((item["initial"], item["initial_name"], item["rhyme"]), ("", None, "ăn"))
        self.assertEqual(item["spelling"], ["ă", "nờ", "ăn"])

    def test_gi_special_case(self):
        item = self.one("giếng")
        self.assertEqual((item["initial"], item["initial_name"], item["rhyme"]), ("g", "giờ", "iêng"))
        self.assertEqual(self.one("gì")["rhyme"], "i")
        self.assertEqual(self.one("gà")["initial"], "g")

    def test_multi_syllable_and_case_insensitive(self):
        result = analyze_word("  Con   MÈO ")
        self.assertEqual([item["text"] for item in result], ["con", "mèo"])
        self.assertTrue(all(item["valid"] for item in result))

    def test_decomposed_unicode_input(self):
        import unicodedata

        self.assertEqual(self.one(unicodedata.normalize("NFD", "mèo"))["tone"], "huyen")

    def test_invalid_syllable_is_flagged_not_rejected(self):
        result = analyze_word("xe taxi")
        self.assertEqual([item["valid"] for item in result], [True, False])
        self.assertEqual(result[1]["spelling"], ["taxi"])
        self.assertIsNone(result[1]["tone"])
        self.assertEqual(len(analysis_warnings(result)), 1)
        self.assertEqual(analyze_word("   "), [])


class SyllableApiTests(unittest.TestCase):
    def setUp(self):
        Session = make_session_factory()
        db = Session()
        ids = seed_users(db)
        category = LessonCategory(name="Động vật", expert_id=ids["expert"])
        db.add(category)
        db.flush()
        lesson = Lesson(category_id=category.id, creator_id=ids["expert"], title="Con vật", level="BEGINNER")
        db.add(lesson)
        db.flush()
        db.add(Vocabulary(lesson_id=lesson.id, word="con mèo"))
        db.commit()
        self.lesson_id = lesson.id
        self.users = {key: load_user(db, user_id) for key, user_id in ids.items()}
        db.close()
        self.current = None

        app = FastAPI()

        @app.middleware("http")
        async def attach_user(request: Request, call_next):
            request.state.user = self.current
            return await call_next(request)

        app.include_router(vocabulary_router, prefix="/api")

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

    def test_preview_endpoint(self):
        response = self.as_user("expert").get("/api/vocabularies/syllables", params={"word": "xe taxi"})
        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["word"], "xe taxi")
        self.assertEqual([s["spelling"] for s in data["syllables"]], [["xờ", "e", "xe"], ["taxi"]])
        self.assertEqual(len(data["warnings"]), 1)

    def test_preview_rejects_blank_word(self):
        api = self.as_user("expert")
        self.assertEqual(api.get("/api/vocabularies/syllables", params={"word": "   "}).status_code, 400)
        self.assertEqual(api.get("/api/vocabularies/syllables").status_code, 422)

    def test_preview_requires_expert_or_admin(self):
        self.assertEqual(self.as_user("admin").get("/api/vocabularies/syllables", params={"word": "cá"}).status_code, 200)
        self.assertEqual(self.as_user("student").get("/api/vocabularies/syllables", params={"word": "cá"}).status_code, 403)

    def test_vocabulary_list_includes_syllables(self):
        body = self.as_user("expert").get(f"/api/lessons/{self.lesson_id}/vocabularies").json()
        syllables = body["data"][0]["syllables"]
        self.assertEqual([s["text"] for s in syllables], ["con", "mèo"])
        self.assertEqual(syllables[1]["tone"], "huyen")


if __name__ == "__main__":
    unittest.main()
