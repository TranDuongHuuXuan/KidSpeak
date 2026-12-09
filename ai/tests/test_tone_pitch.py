"""Cao độ giọng (YIN), căn chỉnh CTC, bộ phân loại thanh và việc kết hợp với wav2vec2.

Chạy (trong thư mục ai):  py -3.14 -m unittest tests.test_tone_pitch
"""
import unittest

import numpy as np

from app.services.constrained_scoring import ConstrainedScorer
from app.services.ctc_align import forced_align, syllable_spans
from app.services.pitch import smooth_f0, yin
from app.services.tone_pitch import ToneClassifier, syllable_features
from app.services.vn_syllable import compose
from tests.fake_engine import FakeEngine

SR = 16000


def glide(start_hz, end_hz, seconds=0.5, middle_hz=None):
    """Tín hiệu có cao độ đi từ start → (middle →) end, kèm họa âm cho giống giọng người."""
    t = np.linspace(0, 1, int(seconds * SR))
    if middle_hz is None:
        freq = start_hz + (end_hz - start_hz) * t
    else:
        freq = np.where(t < 0.5, start_hz + (middle_hz - start_hz) * t * 2, middle_hz + (end_hz - middle_hz) * (t - 0.5) * 2)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    return 0.5 * np.sin(phase) + 0.25 * np.sin(2 * phase) + 0.1 * np.sin(3 * phase)


class PitchTests(unittest.TestCase):
    def test_yin_tracks_rising_pitch(self):
        f0 = smooth_f0(yin(glide(150, 300), SR)[0])
        voiced = f0[~np.isnan(f0)]
        self.assertGreater(len(voiced), 0.8 * len(f0))
        self.assertAlmostEqual(voiced[2], 155, delta=12)
        self.assertAlmostEqual(voiced[-3], 295, delta=15)

    def test_child_range_and_noise(self):
        f0 = yin(glide(380, 380), SR)[0]
        self.assertAlmostEqual(float(np.nanmedian(f0)), 380, delta=8)  # giọng trẻ em ~380 Hz
        noise = np.random.default_rng(1).normal(0, 0.2, SR // 2)
        self.assertTrue(np.isnan(yin(noise, SR)[0]).all())
        self.assertTrue(np.isnan(yin(np.zeros(SR // 2), SR)[0]).all())


class AlignTests(unittest.TestCase):
    def test_forced_align_and_syllable_spans(self):
        engine = FakeEngine("con mèo")
        log_probs = engine.log_probs_for("con mèo").numpy()
        spans = forced_align(log_probs, engine.encode("con mèo"), engine.BLANK_ID)
        self.assertEqual(len(spans), len("con mèo"))
        starts = [a for a, _ in spans]
        self.assertEqual(starts, sorted(starts))
        syllables = syllable_spans(spans, "con mèo", log_probs.shape[0])
        self.assertEqual(len(syllables), 2)
        self.assertLessEqual(syllables[0][1], syllables[1][0] + 1e-9)

    def test_too_short_recording_cannot_align(self):
        engine = FakeEngine("a")
        self.assertIsNone(forced_align(engine.log_probs_for("a").numpy()[:2], engine.encode("con mèo"), engine.BLANK_ID))


class ToneClassifierTests(unittest.TestCase):
    def features_for(self, audio):
        f0 = smooth_f0(yin(audio, SR)[0])
        rms = np.full_like(f0, 0.3)
        return syllable_features(f0, rms, 0.0, len(audio) / SR, float(np.nanmedian(f0)))

    def test_learns_rising_vs_falling_vs_dipping(self):
        rng = np.random.default_rng(3)
        shapes = {"sac": (180, 280, None), "huyen": (220, 160, None), "hoi": (220, 230, 150), "ngang": (220, 222, None)}
        features, labels = [], []
        for tone, (a, b, m) in shapes.items():
            for _ in range(6):
                jitter = rng.uniform(0.9, 1.1)
                features.append(self.features_for(glide(a * jitter, b * jitter, middle_hz=m and m * jitter)))
                labels.append(tone)
        model = ToneClassifier.fit(features, labels)
        for tone, (a, b, m) in shapes.items():
            posterior = model.posterior(self.features_for(glide(a, b, middle_hz=m)), shapes.keys())
            self.assertEqual(max(posterior, key=posterior.get), tone, posterior)
        # Lưu / đọc lại tham số
        again = ToneClassifier.from_dict(model.to_dict())
        sample = self.features_for(glide(180, 280))
        self.assertEqual(model.posterior(sample, ["sac", "huyen"]), again.posterior(sample, ["sac", "huyen"]))
        # Chỉ trả các thanh trong tập ứng viên
        self.assertEqual(set(model.posterior(sample, ["sac", "nang"])), {"sac"})


class FusionTests(unittest.TestCase):
    def test_pitch_evidence_can_overturn_a_wrong_wav2vec2_tone_guess(self):
        # wav2vec2 nghe "meo" (ngang) dù bé đọc "mèo"; cao độ thì nói rõ là huyền
        engine = FakeEngine("meo")
        scorer = ConstrainedScorer(engine.encode, engine.BLANK_ID, engine.UNK_ID)
        log_probs = engine.log_probs_for("meo")
        args = (log_probs, ["mèo"], 0, "huyen", ["ngang", "huyen", "sac", "hoi", "nga", "nang"],
                lambda v: compose("m", "eo", v))
        without = scorer._component(*args)
        self.assertFalse(without["ok"])
        pitch = {"huyen": 0.97, "ngang": 0.01, "sac": 0.005, "hoi": 0.005, "nga": 0.005, "nang": 0.005}
        fused = scorer._component(*args, extra_evidence=pitch, extra_weight=1.0)
        self.assertGreater(fused["p_target"], without["p_target"])
        # Không có bằng chứng thì kết quả như cũ
        self.assertEqual(scorer._component(*args, extra_evidence=None, extra_weight=1.0)["p_target"], without["p_target"])


if __name__ == "__main__":
    unittest.main()
