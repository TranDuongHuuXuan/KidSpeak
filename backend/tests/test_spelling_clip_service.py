"""Kho âm đánh vần dùng chung: tách mảnh, tạo audio còn thiếu, gắn URL cho trang học.

Chạy: venv\\Scripts\\python -m unittest tests.test_spelling_clip_service   (trong thư mục backend)
"""
import unittest
from unittest.mock import patch

import httpx

from app.models.spelling_clip import SpellingClip
from app.service.spelling_clip_service import (
    SpellingClipService,
    collect_clip_texts,
    spelling_clip_service,
    syllable_clip_texts,
)
from app.service.tts_service import TTSService
from app.utils.vietnamese_syllable import analyze_syllable, analyze_word
from tests.chat_fixtures import make_session_factory
from tests.test_tts_service import FakeLessonRepo, FakeMedia, FakeTTSServer, FakeVocabRepo, make_vocab


class ClipTextTests(unittest.TestCase):
    def test_syllable_parts(self):
        self.assertEqual(
            syllable_clip_texts(analyze_syllable("trường")),
            {"syllable": "trường", "initial": "trờ", "rhyme": "ương", "tone": "huyền"},
        )

    def test_stop_coda_rhyme_is_read_with_tone(self):
        info = analyze_syllable("học")
        self.assertEqual(info["rhyme_spoken"], "ọc")
        self.assertEqual(syllable_clip_texts(info)["rhyme"], "ọc")

    def test_no_initial_and_invalid_syllable(self):
        self.assertNotIn("initial", syllable_clip_texts(analyze_syllable("ăn")))
        self.assertEqual(syllable_clip_texts(analyze_syllable("pizza")), {"syllable": "pizza"})

    def test_shared_parts_are_collected_once(self):
        texts = collect_clip_texts(["trường học", "tre"])
        self.assertEqual(list(texts).count("trờ"), 1)
        self.assertEqual(texts["trờ"], "initial")
        self.assertEqual(texts["ngang"], "tone")


class ClipServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.Session = make_session_factory()
        self.db = self.Session()
        self.addCleanup(self.Session.kw["bind"].dispose)
        self.addCleanup(self.db.close)
        self.server = FakeTTSServer()
        self.media = FakeMedia()
        tts = TTSService(
            media=self.media, base_url="http://tts.test", timeout=5, max_retries=0,
            retry_backoff=0, transport=httpx.MockTransport(self.server),
        )
        self.service = SpellingClipService(media=self.media, tts=tts, delay=0)
        SpellingClipService._in_progress.clear()

    def clip(self, text):
        return self.db.query(SpellingClip).filter_by(text=text).one()

    async def test_generates_each_part_once_with_spelling_voice(self):
        summary = await self.service.ensure_for_words(self.db, ["mèo", "mẹ"])

        # mèo: mờ, eo, huyền, mèo — mẹ: (mờ), e, nặng, mẹ
        self.assertEqual(summary, {"total": 7, "created": 7, "failed": 0, "skipped": 0})
        request = next(r for r in self.server.requests if r["text"] == "eo")
        self.assertEqual(request["types"], ["spelling"])
        self.assertEqual(request["spelling_text"], "eo")  # đọc nguyên văn, không đánh vần lại
        clip = self.clip("mờ")
        self.assertEqual((clip.status, clip.kind), ("ready", "initial"))
        self.assertEqual(clip.object_key, f"spelling-clips/{clip.id}.wav")
        self.assertIn(clip.object_key, self.media.objects)

        again = await self.service.ensure_for_words(self.db, ["mèo", "mẹ"])
        self.assertEqual((again["created"], again["skipped"]), (0, 7))
        self.assertEqual(len(self.server.requests), 7)

    async def test_failed_clip_is_retried_next_time(self):
        self.service.tts.transport = httpx.MockTransport(FakeTTSServer(fail={"spelling"}))
        summary = await self.service.ensure_for_words(self.db, ["bà"])
        self.assertEqual(summary["failed"], 4)
        self.assertEqual(self.clip("bà").status, "failed")
        self.assertTrue(self.clip("bà").error)

        self.service.tts.transport = httpx.MockTransport(self.server)
        summary = await self.service.ensure_for_words(self.db, ["bà"])
        self.assertEqual(summary["created"], 4)
        self.assertEqual(self.clip("bà").status, "ready")

    async def test_recorded_clip_is_never_overwritten(self):
        self.db.add(SpellingClip(text="bờ", kind="initial", status="ready", source="recorded",
                                 object_key="spelling-clips/manual.wav"))
        self.db.commit()
        await self.service.ensure_for_words(self.db, ["bà"], regenerate=True)
        self.assertNotIn("bờ", [r["text"] for r in self.server.requests])
        self.assertEqual(self.clip("bờ").object_key, "spelling-clips/manual.wav")

    async def test_tts_down_never_raises(self):
        self.service.tts.transport = httpx.MockTransport(FakeTTSServer(down=True))
        summary = await self.service.ensure_for_words(self.db, ["cá"])
        self.assertEqual(summary["failed"], summary["total"])

    async def test_attach_urls_only_for_ready_clips(self):
        await self.service.ensure_for_words(self.db, ["mèo"])
        self.clip("huyền").status = "failed"
        self.db.commit()

        syllables = analyze_word("mèo")
        self.service.attach_urls(self.db, [syllables])
        meo = syllables[0]
        self.assertIn(f"spelling-clips/{self.clip('mờ').id}.wav", meo["initial_audio_url"])
        self.assertIn(f"spelling-clips/{self.clip('eo').id}.wav", meo["rhyme_audio_url"])
        self.assertIsNone(meo["tone_audio_url"])
        self.assertIn(f"spelling-clips/{self.clip('mèo').id}.wav", meo["syllable_audio_url"])

    async def test_lesson_audio_generation_fills_the_clip_bank(self):
        vocab = make_vocab(3, word="cá")
        TTSService._in_progress.clear()
        tts = TTSService(
            media=self.media, repo=FakeVocabRepo([vocab]),
            lesson_repo=FakeLessonRepo(None), base_url="http://tts.test", timeout=5,
            max_retries=0, retry_backoff=0, transport=httpx.MockTransport(self.server),
        )
        tts._spelling_clips = SpellingClipService(media=self.media, tts=tts, delay=0)
        with patch.object(TTSService, "_maybe_activate_lesson", return_value=None):
            await tts.generate_for_lesson(self.db, 1)
        self.assertEqual(vocab.spelling_audio_status, "ready")
        self.assertEqual(self.clip("cờ").status, "ready")
        self.assertEqual(self.clip("sắc").status, "ready")


    async def test_retrying_one_word_also_fills_its_missing_clips(self):
        vocab = make_vocab(5, word="bé")
        vocab.normal_audio_status = "failed"
        TTSService._in_progress.clear()
        tts = TTSService(
            media=self.media, repo=FakeVocabRepo([vocab]),
            lesson_repo=FakeLessonRepo(None), base_url="http://tts.test", timeout=5,
            max_retries=0, retry_backoff=0, transport=httpx.MockTransport(self.server),
        )
        tts._spelling_clips = SpellingClipService(media=self.media, tts=tts, delay=0)
        with patch.object(TTSService, "_maybe_activate_lesson", return_value=None):
            await tts.retry_failed(self.db, vocab.id)
        self.assertEqual(self.clip("bé").status, "ready")
        self.assertEqual(self.clip("e").status, "ready")


class StudentLessonClipUrlTests(unittest.TestCase):
    def test_lesson_detail_attaches_clip_urls(self):
        from tests.test_student_lesson_progress import StudentLessonApiTests

        case = StudentLessonApiTests("test_lesson_detail_returns_approved_words_with_stats")
        case.setUp()
        self.addCleanup(case.doCleanups)
        lesson, _ = case.make_lesson("Lớp", words=0)
        from app.models.vocabulary import Vocabulary

        case.db.add(Vocabulary(lesson_id=lesson, word="cá", approval_status="approved"))
        case.db.add(SpellingClip(text="cờ", kind="initial", status="ready", object_key="spelling-clips/1.wav"))
        case.db.commit()

        with patch.object(spelling_clip_service, "media", FakeMedia()):
            data = case.get(f"/{lesson}")
        syllable = data["vocabularies"][0]["syllables"][0]
        self.assertEqual(syllable["rhyme_spoken"], "a")  # cờ – a – ca – sắc – cá
        self.assertIn("spelling-clips/1.wav", syllable["initial_audio_url"])
        self.assertIsNone(syllable["rhyme_audio_url"])


if __name__ == "__main__":
    unittest.main()
