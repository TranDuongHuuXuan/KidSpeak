"""Test POST /score của AI service.

Model wav2vec2 được thay bằng hàm giả (không cần tải 1,2 GB); ffmpeg chuyển định dạng là thật.
Chạy (trong thư mục ai):  python -m unittest tests.test_score_api
"""
import io
import math
import os
import struct
import unittest
import wave

os.environ["PRELOAD_MODEL"] = "0"  # không nạp model thật khi import app

from fastapi.testclient import TestClient  # noqa: E402

import app.main as ai_main  # noqa: E402
from tests.fake_engine import FakeEngine  # noqa: E402


def make_wav(seconds: float, sample_rate: int = 44100) -> bytes:
    """Sóng sin 440 Hz, stereo 44,1 kHz — khác định dạng đích để kiểm tra bước chuyển đổi."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        frames = bytearray()
        for i in range(int(seconds * sample_rate)):
            sample = int(8000 * math.sin(2 * math.pi * 440 * i / sample_rate))
            frames += struct.pack("<hh", sample, sample)
        wav.writeframes(bytes(frames))
    return buffer.getvalue()


class ScoreEndpointTests(unittest.TestCase):
    def setUp(self):
        self.heard = []
        test = self

        class RecordingEngine(FakeEngine):
            def infer(self, wav_path):
                import soundfile as sf

                info = sf.info(wav_path)
                test.heard.append((info.samplerate, info.channels))
                return super().infer(wav_path)

        self.engine = RecordingEngine("con mèo")
        self._original = ai_main._engine
        ai_main._engine = self.engine
        self.client = TestClient(ai_main.app)

    def tearDown(self):
        ai_main._engine = self._original

    def post(self, data: bytes, word="con mèo", name="rec.wav"):
        return self.client.post("/score", data={"target_word": word}, files={"file": (name, data, "audio/wav")})

    def test_correct_reading_scores_100_and_audio_is_converted_to_16k_mono(self):
        response = self.post(make_wav(1.0))
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["diem"], 100)
        self.assertFalse(body["loi_am_dau"] or body["loi_van"] or body["loi_thanh_dieu"])
        self.assertEqual(self.heard, [(16000, 1)])
        self.assertAlmostEqual(body["thoi_luong_giay"], 1.0, places=1)
        self.assertEqual(body["phuong_phap"], "rang_buoc_ctc")

    def test_wrong_tone_is_reported(self):
        self.engine.spoken = "con meo"  # đọc thiếu thanh huyền
        body = self.post(make_wav(1.0)).json()
        self.assertTrue(body["loi_thanh_dieu"])
        self.assertFalse(body["loi_am_dau"])
        self.assertLess(body["diem"], 100)
        self.assertEqual(body["chi_tiet"]["theo_tu"][1]["thanh_chuan"], "huyen")
        self.assertEqual(body["chi_tiet"]["theo_tu"][1]["thanh_doc"], "ngang")

    def test_bad_inputs(self):
        self.assertEqual(self.post(b"").status_code, 400)
        self.assertEqual(self.post(b"not audio at all").status_code, 400)
        self.assertEqual(self.post(make_wav(0.1)).status_code, 400)  # quá ngắn
        self.assertEqual(self.post(make_wav(1.0), word="   ").status_code, 400)

    def test_foreign_word_falls_back_to_text_scoring(self):
        self.engine.spoken = "ok"
        body = self.post(make_wav(1.0), word="OK 你好").json()
        self.assertEqual(body["phuong_phap"], "so_chu")

    def test_text_method_can_be_forced(self):
        original = ai_main.SCORING_METHOD
        ai_main.SCORING_METHOD = "text"
        try:
            body = self.post(make_wav(1.0)).json()
            self.assertEqual(body["phuong_phap"], "so_chu")
            self.assertEqual(body["diem"], 100)
        finally:
            ai_main.SCORING_METHOD = original

    def test_model_not_ready_returns_503(self):
        ai_main._engine = None

        def broken():
            raise RuntimeError("no model")

        original = ai_main.get_engine
        ai_main.get_engine = broken
        try:
            self.assertEqual(self.post(make_wav(1.0)).status_code, 503)
        finally:
            ai_main.get_engine = original


if __name__ == "__main__":
    unittest.main()
