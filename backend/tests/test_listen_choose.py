"""Trò «Nghe và chọn» (học thử): /api/guest/listen-choose và audio đọc mẫu.

TTS Service và MinIO được giả lập.
Chạy: venv\\Scripts\\python -m unittest tests.test_listen_choose   (trong thư mục backend)
"""
import asyncio
import unicodedata
import unittest
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.controller import guest_learning_controller as controller
from app.core.database import get_db
from app.service.listen_choose_service import (
    GROUPS,
    PAIRS,
    WORDS,
    ListenChooseService,
    audio_object_key,
)
from app.service.system_settings_service import system_settings_service
from app.service.tts_service import TTSServiceError
from tests.chat_fixtures import load_user, make_session_factory, seed_users


class FakeMedia:
    def __init__(self):
        self.objects = {}

    def object_exists(self, key):
        return key in self.objects

    def put_bytes(self, key, data, content_type, metadata):
        self.objects[key] = (data, content_type, metadata)

    def sign_url(self, key):
        return f"https://minio.test/{key}?sig=1"


class FakeTTS:
    calls: list[str] = []
    result: object = None

    async def _request_vocabulary_audio(self, word, audio_types):
        FakeTTS.calls.append(word)
        await asyncio.sleep(0)
        if isinstance(FakeTTS.result, Exception):
            raise FakeTTS.result
        return {"normal": FakeTTS.result}


class ListenChooseDataTests(unittest.TestCase):
    def test_pairs_are_minimal_pairs_of_their_group(self):
        groups = {g.key for g in GROUPS}
        self.assertEqual(len(WORDS), 2 * len(PAIRS), "khóa từ phải duy nhất")
        for group, a, b in PAIRS:
            self.assertIn(group, groups)
            self.assertNotEqual(a.text, b.text)
            for word in (a, b):
                self.assertRegex(word.key, r"^[a-z0-9-]+$")
                self.assertTrue(word.emoji and word.meaning)
            if group == "hoi-nga":
                # Chỉ khác dấu thanh: bỏ dấu thì giống hệt nhau
                strip = lambda t: unicodedata.normalize("NFD", t).replace("̉", "").replace("̃", "")
                self.assertEqual(strip(a.text), strip(b.text))
            else:
                # Chỉ khác âm đầu của nhóm (thứ tự hai từ không quan trọng)
                first, second = group.split("-")
                if not a.text.startswith(first):
                    a, b = b, a
                self.assertTrue(a.text.startswith(first) and b.text.startswith(second), (a.text, b.text))
                self.assertEqual(a.text[len(first):], b.text[len(second):])

    def test_audio_key_changes_with_text(self):
        word = WORDS["tre"]
        self.assertRegex(audio_object_key(word), r"^listen-choose/tre-[0-9a-f]{10}\.wav$")
        changed = type(word)(word.key, "trè", word.emoji, word.meaning)
        self.assertNotEqual(audio_object_key(word), audio_object_key(changed))


class ListenChooseApiTests(unittest.TestCase):
    def setUp(self):
        Session = make_session_factory()
        db = Session()
        ids = seed_users(db)
        self.admin = load_user(db, ids["admin"])
        db.close()
        self.Session = Session
        self.addCleanup(Session.kw["bind"].dispose)

        FakeTTS.calls = []
        FakeTTS.result = b"RIFF-fake-wav"
        self.media = FakeMedia()
        self.service = ListenChooseService(media=self.media, tts_factory=FakeTTS)
        patch = mock.patch.object(controller, "listen_choose_service", self.service)
        patch.start()
        self.addCleanup(patch.stop)

        app = FastAPI()
        app.include_router(controller.guest_learning_router, prefix="/api")

        def override_db():
            session = Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        system_settings_service.invalidate()
        self.addCleanup(system_settings_service.invalidate)
        self.client = TestClient(app)

    def test_game_data_lists_groups_and_pairs(self):
        res = self.client.get("/api/guest/listen-choose")
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual([g["key"] for g in data["groups"]], ["n-l", "s-x", "tr-ch", "hoi-nga"])
        self.assertEqual(len(data["pairs"]), len(PAIRS))
        self.assertEqual(set(data["pairs"][0]["words"][0]), {"key", "text", "emoji", "meaning"})

    def test_audio_is_generated_once_then_reused(self):
        res = self.client.get("/api/guest/listen-choose/audio/tre")
        self.assertEqual(res.status_code, 200, res.text)
        key = audio_object_key(WORDS["tre"])
        self.assertEqual(res.json()["data"]["url"], f"https://minio.test/{key}?sig=1")
        self.assertEqual(self.media.objects[key][:2], (b"RIFF-fake-wav", "audio/wav"))
        self.client.get("/api/guest/listen-choose/audio/tre")
        self.assertEqual(FakeTTS.calls, ["tre"])

    def test_concurrent_requests_call_tts_once(self):
        async def run():
            return await asyncio.gather(*(self.service.audio_url("se") for _ in range(3)))

        urls = asyncio.run(run())
        self.assertEqual(len(set(urls)), 1)
        self.assertEqual(FakeTTS.calls, ["sẻ"])

    def test_unknown_word_is_rejected_without_tts(self):
        res = self.client.get("/api/guest/listen-choose/audio/con-meo-bat-ky")
        self.assertEqual((res.status_code, res.json()["code"]), (404, "WORD_NOT_FOUND"))
        self.assertEqual(FakeTTS.calls, [])

    def test_tts_down_returns_503_and_stores_nothing(self):
        for failure in (TTSServiceError("down"), "TTS lỗi"):
            FakeTTS.result = failure
            res = self.client.get("/api/guest/listen-choose/audio/lo")
            self.assertEqual((res.status_code, res.json()["code"]), (503, "AUDIO_UNAVAILABLE"))
        self.assertEqual(self.media.objects, {})

    def test_feature_off_blocks_game(self):
        db = self.Session()
        try:
            system_settings_service.update(
                db, {"features": {"guest.learning": {"state": "off", "message": ""}}}, self.admin)
        finally:
            db.close()
        self.assertEqual(self.client.get("/api/guest/listen-choose").status_code, 403)
        res = self.client.get("/api/guest/listen-choose/audio/tre")
        self.assertEqual((res.status_code, res.json()["code"]), (403, "FEATURE_DISABLED"))
        self.assertEqual(FakeTTS.calls, [])


if __name__ == "__main__":
    unittest.main()
