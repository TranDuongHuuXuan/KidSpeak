"""Test endpoint /api/tts/generate-vocabulary.

gTTS (gọi Google qua Internet) được thay bằng MP3 thật do FFmpeg sinh ra, nên
toàn bộ bước MP3 → WAV, kiểm tra file và đóng gói multipart vẫn chạy thật.

Chạy: venv\\Scripts\\python -m unittest discover -s tests   (trong thư mục text-to-speech)
"""
import io
import json
import os
import subprocess
import sys
import unittest
import wave
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as tts_app  # noqa: E402


def _sine_mp3(seconds=1.0):
    result = subprocess.run(
        [
            tts_app.FFMPEG_PATH, "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-f", "mp3", "pipe:1",
        ],
        capture_output=True,
        check=True,
    )
    return result.stdout


SINE_MP3 = _sine_mp3()


def parse_multipart(body: bytes, content_type: str) -> dict:
    boundary = content_type.split("boundary=", 1)[1].strip().encode()
    parts = {}
    for raw in body.split(b"--" + boundary)[1:]:
        if raw.startswith(b"--"):
            break
        head, _, payload = raw[2:].partition(b"\r\n\r\n")
        name = head.split(b'name="', 1)[1].split(b'"', 1)[0].decode()
        parts[name] = payload[:-2]  # bỏ CRLF cuối phần
    return parts


class FakeEngine:
    """Thay _synthesize_mp3: ghi lại lời gọi và cho phép làm hỏng từng loại."""

    def __init__(self, fail_texts=()):
        self.calls = []
        self.fail_texts = set(fail_texts)

    def __call__(self, text, language="vi", slow=False, voice="default"):
        self.calls.append({"text": text, "language": language, "slow": slow})
        if text in self.fail_texts:
            raise RuntimeError("Google TTS 429 Too Many Requests")
        return SINE_MP3


class GenerateVocabularyAudioTests(unittest.TestCase):
    def setUp(self):
        self.client = tts_app.app.test_client()

    def post(self, engine, body, query=""):
        with mock.patch.object(tts_app, "_synthesize_mp3", engine):
            return self.client.post(
                "/api/tts/generate-vocabulary" + query,
                data=json.dumps(body),
                content_type="application/json",
            )

    def wav_duration(self, data):
        with wave.open(io.BytesIO(data), "rb") as wav_file:
            return wav_file.getnframes() / wav_file.getframerate()

    def assert_playable_wav(self, data):
        self.assertEqual(data[:4], b"RIFF")
        # Header phải khớp kích thước thật (FFmpeg ghi pipe để 0xFFFFFFFF).
        self.assertEqual(int.from_bytes(data[4:8], "little") + 8, len(data))
        with wave.open(io.BytesIO(data), "rb") as wav_file:
            self.assertEqual(wav_file.getnchannels(), 1)
            self.assertEqual(wav_file.getframerate(), 22050)
            duration = wav_file.getnframes() / wav_file.getframerate()
        # Nguồn sine dài 1 giây (MP3 có thêm vài chục ms đệm); audio từ vựng được
        # tăng tốc ×1.25 (normal) / ×1.88 (spelling) nên ngắn hơn (~0.8 / ~0.55 giây).
        self.assertGreater(duration, 0.45)
        self.assertLess(duration, 1.5)

    def test_both_audio_success_returns_two_independent_files(self):
        engine = FakeEngine()
        response = self.post(engine, {"text": "quả táo", "language": "vi"})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.mimetype.startswith("multipart/form-data"))
        parts = parse_multipart(response.data, response.headers["Content-Type"])
        metadata = json.loads(parts["metadata"])

        self.assertTrue(metadata["success"])
        self.assertFalse(metadata["partial"])
        self.assertEqual(metadata["content_type"], "audio/wav")
        self.assert_playable_wav(parts["spelling"])
        self.assert_playable_wav(parts["normal"])
        self.assertEqual(metadata["results"]["spelling"]["size"], len(parts["spelling"]))

        # Spelling đọc chậm từ nội dung đánh vần; normal đọc nguyên từ, tốc độ thường.
        by_slow = {call["slow"]: call["text"] for call in engine.calls}
        self.assertEqual(by_slow[False], "quả táo")
        self.assertIn("quờ, a, qua, hỏi, quả", by_slow[True])

    def test_custom_spelling_text_is_used_as_is(self):
        engine = FakeEngine()
        response = self.post(engine, {"text": "bà", "spelling_text": "bờ, a, ba, huyền, bà"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("bờ, a, ba, huyền, bà", [call["text"] for call in engine.calls])

    def test_spelling_failure_still_returns_normal_audio(self):
        engine = FakeEngine(fail_texts={"bờ, a, ba, huyền, bà"})
        response = self.post(engine, {"text": "bà"})

        parts = parse_multipart(response.data, response.headers["Content-Type"])
        metadata = json.loads(parts["metadata"])
        self.assertEqual(response.status_code, 200)
        self.assertTrue(metadata["partial"])
        self.assertFalse(metadata["results"]["spelling"]["success"])
        self.assertIn("429", metadata["results"]["spelling"]["error"])
        self.assertNotIn("spelling", parts)
        self.assert_playable_wav(parts["normal"])

    def test_normal_failure_still_returns_spelling_audio(self):
        engine = FakeEngine(fail_texts={"bà"})
        response = self.post(engine, {"text": "bà", "spelling_text": "bờ, a, ba, huyền"})

        parts = parse_multipart(response.data, response.headers["Content-Type"])
        metadata = json.loads(parts["metadata"])
        self.assertTrue(metadata["partial"])
        self.assertFalse(metadata["results"]["normal"]["success"])
        self.assert_playable_wav(parts["spelling"])

    def test_both_failures_return_502_without_success(self):
        engine = FakeEngine(fail_texts={"bà", "bờ, a, ba, huyền, bà"})
        response = self.post(engine, {"text": "bà"})

        self.assertEqual(response.status_code, 502)
        body = response.get_json()
        self.assertFalse(body["success"])
        self.assertTrue(body["results"]["spelling"]["error"])
        self.assertTrue(body["results"]["normal"]["error"])

    def test_empty_audio_from_engine_is_rejected(self):
        response = self.post(lambda *a, **k: b"", {"text": "bà"})
        self.assertEqual(response.status_code, 502)

    def test_types_allows_regenerating_a_single_file(self):
        engine = FakeEngine()
        response = self.post(engine, {"text": "bà", "types": ["spelling"]})

        parts = parse_multipart(response.data, response.headers["Content-Type"])
        self.assertEqual(set(parts), {"metadata", "spelling"})
        self.assertEqual(len(engine.calls), 1)

    def test_mp3_output_and_json_response_mode(self):
        response = self.post(FakeEngine(), {"text": "cat", "language": "en", "output_format": "mp3"},
                             query="?response=json")
        body = response.get_json()
        self.assertEqual(body["content_type"], "audio/mpeg")
        self.assertEqual(body["spelling_text"], "c, a, t. cat")
        import base64
        self.assertTrue(base64.b64decode(body["results"]["normal"]["data_base64"]).startswith(b"ID3"))

    def test_validation_errors(self):
        cases = [
            {},
            {"text": ""},
            {"text": "bà", "language": "fr"},
            {"text": "bà", "voice": "robot"},
            {"text": "bà", "output_format": "flac"},
            {"text": "bà", "types": ["slow"]},
            {"text": "x" * 501},
        ]
        for body in cases:
            with self.subTest(body=body):
                self.assertEqual(self.post(FakeEngine(), body).status_code, 400)

    def test_vocabulary_audio_is_faster_than_engine_output(self):
        response = self.post(FakeEngine(), {"text": "cá"})
        parts = parse_multipart(response.data, response.headers["Content-Type"])
        with mock.patch.object(tts_app, "_synthesize_mp3", FakeEngine()):
            original = self.wav_duration(tts_app.synthesize("cá"))  # không đổi tốc độ
        for name, tempo in (("normal", tts_app.NORMAL_AUDIO_TEMPO),
                            ("spelling", tts_app.SPELLING_AUDIO_TEMPO)):
            with self.subTest(audio=name):
                self.assertAlmostEqual(
                    self.wav_duration(parts[name]), original / tempo, delta=0.06
                )

    def test_mp3_output_is_also_faster(self):
        response = self.post(FakeEngine(), {"text": "cá", "output_format": "mp3"})
        parts = parse_multipart(response.data, response.headers["Content-Type"])
        self.assertNotEqual(parts["normal"], SINE_MP3)  # đã encode lại với atempo
        self.assertTrue(parts["normal"].startswith(b"ID3") or parts["normal"][0] == 0xFF)

    def test_legacy_api_tts_endpoint_still_works(self):
        with mock.patch.object(tts_app, "_synthesize_mp3", FakeEngine()):
            response = self.client.post("/api/tts", json={"text": "bà"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "audio/wav")
        self.assert_playable_wav(response.data)


class VietnameseSpellingTests(unittest.TestCase):
    """Đánh vần theo cách ghép âm: âm đầu → vần → tiếng → thanh → tiếng có dấu."""

    CASES = {
        "cá": "cờ, a, ca, sắc, cá",
        "Cá": "cờ, a, ca, sắc, cá",
        "bà": "bờ, a, ba, huyền, bà",
        "táo": "tờ, ao, tao, sắc, táo",          # vần đọc liền, không tách a – o
        "hoa": "hờ, oa, hoa",                     # âm đệm nằm trong vần
        "con": "cờ, on, con",
        "phở": "phờ, ơ, phơ, hỏi, phở",
        "nghiêng": "ngờ, iêng, nghiêng",
        "thuyền": "thờ, uyên, thuyên, huyền, thuyền",
        "chuối": "chờ, uôi, chuôi, sắc, chuối",
        "học": "hờ, ọc, học",                     # âm cuối c/ch/p/t: vần mang sẵn thanh
        "các": "cờ, ác, các",
        "đạp": "đờ, ạp, đạp",
        "quả": "quờ, a, qua, hỏi, quả",
        "gì": "giờ, i, gi, huyền, gì",
        "gìn": "giờ, in, gin, huyền, gìn",
        "giếng": "giờ, iêng, giêng, sắc, giếng",
        "ăn": "ă, nờ, ăn",
        "ếch": "ê, chờ, ếch",
        "áo": "ao, sắc, áo",
    }

    def test_single_syllables(self):
        for word, expected in self.CASES.items():
            with self.subTest(word=word):
                self.assertEqual(tts_app.build_vietnamese_spelling(word), expected)

    def test_never_spells_letter_by_letter(self):
        for word in ("táo", "chuối", "thuyền", "nghiêng"):
            with self.subTest(word=word):
                steps = tts_app.spell_word_steps(word)
                self.assertFalse({"a", "o", "u", "i", "ê"} & set(steps[1:]), steps)

    def test_multi_syllable_word_spells_each_then_reads_whole(self):
        self.assertEqual(
            tts_app.build_vietnamese_spelling("con mèo"),
            "cờ, on, con. mờ, eo, meo, huyền, mèo. con mèo",
        )

    def test_unicode_nfd_input(self):
        import unicodedata
        self.assertEqual(
            tts_app.build_vietnamese_spelling(unicodedata.normalize("NFD", "cá")),
            "cờ, a, ca, sắc, cá",
        )

    def test_legacy_spell_mode_does_not_repeat_word(self):
        self.assertEqual(tts_app.process_spelling("cá", "spell"), "cờ, a, ca, sắc, cá")
        self.assertEqual(tts_app.process_spelling("cá", "normal"), "cá")


if __name__ == "__main__":
    unittest.main()
