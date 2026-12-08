"""Bằng chứng thanh điệu từ cao độ giọng cho từng tiếng của từ chuẩn.

Căn chỉnh CTC (đầu ra wav2vec2 đã có) → khoảng thời gian từng tiếng → đường F0 (YIN) →
đặc trưng → xác suất 6 thanh (tone_pitch.ToneClassifier). Mọi lỗi đều trả None cho tiếng đó:
chấm vẫn chạy bình thường, chỉ không có bằng chứng cao độ.
"""
import logging

import numpy as np

from .ctc_align import forced_align, syllable_spans
from .tone_pitch import load_classifier, pitch_track, reference_pitch, syllable_features

logger = logging.getLogger(__name__)


def syllable_pitch_features(audio, sample_rate, log_probs, words, encode, blank_id):
    """[(đặc trưng | None)] cho từng tiếng; None cả danh sách nếu không căn chỉnh được."""
    text = " ".join(words)
    lp = log_probs.detach().cpu().numpy() if hasattr(log_probs, "detach") else np.asarray(log_probs)
    spans = forced_align(lp, encode(text), blank_id)
    if spans is None:
        return None
    f0, rms = pitch_track(np.asarray(audio, dtype=np.float64), sample_rate)
    reference = reference_pitch(f0)
    return [syllable_features(f0, rms, start, end, reference)
            for start, end in syllable_spans(spans, text, lp.shape[0])]


def tone_pitch_evidence(audio, sample_rate, log_probs, words, encode, blank_id, candidate_lists):
    empty = [None] * len(words)
    classifier = load_classifier()
    if classifier is None:
        return empty
    try:
        features = syllable_pitch_features(audio, sample_rate, log_probs, words, encode, blank_id)
    except Exception:
        logger.exception("Pitch analysis failed; scoring tones with wav2vec2 only.")
        return empty
    if features is None:
        return empty
    return [classifier.posterior(f, candidates) or None if f is not None else None
            for f, candidates in zip(features, candidate_lists)]
