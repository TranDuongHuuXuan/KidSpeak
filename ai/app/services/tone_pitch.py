"""Nhận diện thanh điệu từ đường cao độ giọng (F0) — bổ trợ cho wav2vec2 khi chấm thanh.

Mỗi tiếng → vector đặc trưng hình dạng đường giọng (đã chuẩn hóa theo giọng của chính người đọc,
tính bằng nửa cung — semitone — so với cao độ trung vị của cả bản ghi), rồi phân loại 6 thanh bằng
Gaussian Naive Bayes (tham số học từ audio mẫu của hệ thống: tools/train_tone_model.py).

Thanh điệu tiếng Việt (giọng Bắc) theo hình dạng:
  ngang  đều, cao vừa         huyền  thấp, đi xuống nhẹ     sắc  đi lên
  hỏi    xuống rồi lên (trũng)  ngã    lên, ngắt giữa chừng  nặng thấp, xuống nhanh, dừng gắt
"""
import json
from pathlib import Path

import numpy as np

from .pitch import HOP_SECONDS, smooth_f0, yin
from .vn_syllable import TONES

MODEL_PATH = Path(__file__).with_name("tone_model.json")
MIN_VOICED_FRAMES = 4

FEATURE_NAMES = (
    "p0", "p1", "p2", "p3", "p4",   # đường giọng lấy mẫu 5 điểm, trừ trung bình của chính tiếng (hình dạng)
    "level",                          # cao độ trung bình của tiếng so với cả bản ghi (thấp / cao)
    "slope",                          # độ dốc (nửa cung trên độ dài tiếng)
    "curve",                          # độ cong (dương: trũng giữa — đặc trưng thanh hỏi)
    "min_pos",                        # vị trí điểm thấp nhất (0 đầu → 1 cuối)
    "dip",                            # độ sâu điểm trũng so với hai đầu
    "range",                          # biên độ lên xuống
    "duration",                       # độ dài phần có giọng (giây)
    "voiced_ratio",                   # tỉ lệ khung có giọng trong tiếng (ngắt giọng → thấp: ngã, nặng)
    "max_jump",                       # bước nhảy cao độ lớn nhất giữa hai khung liền nhau (ngã)
    "end_drop",                       # năng lượng cuối tiếng so với đỉnh (nặng tắt gắt → thấp)
)


def pitch_track(audio: np.ndarray, sample_rate: int = 16000):
    f0, periodicity, rms = yin(audio, sample_rate)
    return smooth_f0(f0), rms


def syllable_features(f0: np.ndarray, rms: np.ndarray, start: float, end: float, reference_hz: float):
    """Đặc trưng của một tiếng trong khoảng [start, end] giây; None nếu quá ít khung có giọng."""
    a, b = int(start / HOP_SECONDS), max(int(start / HOP_SECONDS) + 1, int(np.ceil(end / HOP_SECONDS)))
    segment = f0[a:b]
    energy = rms[a:b]
    voiced = np.where(~np.isnan(segment))[0]
    if voiced.size < MIN_VOICED_FRAMES or not reference_hz or reference_hz <= 0:
        return None
    first, last = voiced[0], voiced[-1]
    semitones = 12 * np.log2(segment[first:last + 1] / reference_hz)
    positions = np.arange(first, last + 1)
    known = ~np.isnan(semitones)
    contour = np.interp(positions, positions[known], semitones[known])
    x = np.linspace(0, 1, contour.size)
    samples = np.interp(np.linspace(0, 1, 5), x, contour)
    mean = float(contour.mean())
    slope, _ = np.polyfit(x, contour, 1) if contour.size >= 2 else (0.0, 0.0)
    curve = np.polyfit(x, contour, 2)[0] if contour.size >= 3 else 0.0
    min_index = int(np.argmin(contour))
    dip = float(min(contour[0], contour[-1]) - contour[min_index])
    jumps = np.abs(np.diff(semitones[known])) if known.sum() >= 2 else np.array([0.0])
    peak = float(energy.max()) if energy.size else 0.0
    tail = energy[max(0, last - 2):last + 1]
    return np.array([
        *(samples - mean),
        mean,
        float(slope),
        float(curve),
        min_index / max(1, contour.size - 1),
        dip,
        float(contour.max() - contour.min()),
        (last - first + 1) * HOP_SECONDS,
        voiced.size / max(1, segment.size),
        float(jumps.max()),
        float(tail.mean() / peak) if peak > 0 else 0.0,
    ])


def reference_pitch(f0: np.ndarray) -> float:
    voiced = f0[~np.isnan(f0)]
    return float(np.median(voiced)) if voiced.size else 0.0


class ToneClassifier:
    """Gaussian Naive Bayes trên đặc trưng đã chuẩn hóa, prior đều giữa các thanh."""

    def __init__(self, means: dict, variances: dict, feature_mean, feature_std):
        self.means = {t: np.asarray(v) for t, v in means.items()}
        self.variances = {t: np.asarray(v) for t, v in variances.items()}
        self.feature_mean = np.asarray(feature_mean)
        self.feature_std = np.asarray(feature_std)

    @classmethod
    def fit(cls, features: list[np.ndarray], tones: list[str], var_floor: float = 0.05):
        data = np.vstack(features)
        feature_mean = data.mean(axis=0)
        feature_std = data.std(axis=0) + 1e-6
        z = (data - feature_mean) / feature_std
        labels = np.asarray(tones)
        means, variances = {}, {}
        pooled = z.var(axis=0)
        for tone in TONES:
            rows = z[labels == tone]
            if len(rows) >= 2:
                means[tone] = rows.mean(axis=0)
                # Ít mẫu thì kéo phương sai về phương sai chung để không quá tự tin
                weight = len(rows) / (len(rows) + 5)
                variances[tone] = np.maximum(weight * rows.var(axis=0) + (1 - weight) * pooled, var_floor)
            elif len(rows) == 1:
                means[tone] = rows[0]
                variances[tone] = np.maximum(pooled, var_floor)
        return cls(means, variances, feature_mean, feature_std)

    def log_likelihoods(self, feature: np.ndarray) -> dict[str, float]:
        z = (np.asarray(feature) - self.feature_mean) / self.feature_std
        out = {}
        for tone, mean in self.means.items():
            var = self.variances[tone]
            out[tone] = float(-0.5 * np.sum(np.log(2 * np.pi * var) + (z - mean) ** 2 / var))
        return out

    def posterior(self, feature: np.ndarray, candidates, temperature: float = 1.0) -> dict[str, float]:
        """Xác suất từng thanh trong tập candidates (thanh chưa học được → bỏ qua)."""
        ll = self.log_likelihoods(feature)
        usable = [t for t in candidates if t in ll]
        if not usable:
            return {}
        scores = np.array([ll[t] / temperature for t in usable])
        scores = np.exp(scores - scores.max())
        scores /= scores.sum()
        return dict(zip(usable, scores.tolist()))

    def to_dict(self) -> dict:
        return {
            "features": list(FEATURE_NAMES),
            "feature_mean": self.feature_mean.tolist(),
            "feature_std": self.feature_std.tolist(),
            "means": {t: v.tolist() for t, v in self.means.items()},
            "variances": {t: v.tolist() for t, v in self.variances.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ToneClassifier":
        return cls(data["means"], data["variances"], data["feature_mean"], data["feature_std"])


_cached: ToneClassifier | None = None


def load_classifier(path: Path = MODEL_PATH) -> ToneClassifier | None:
    """Đọc tham số đã học; None nếu chưa có file (khi đó chỉ dùng wav2vec2)."""
    global _cached
    if _cached is None and path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        _cached = ToneClassifier.from_dict(data["model"])
    return _cached
