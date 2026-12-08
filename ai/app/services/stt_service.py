"""
Speech-to-Text service using wav2vec2 fine-tuned on Vietnamese.

Model: nguyenvulebinh/wav2vec2-base-vietnamese-250h (~1.2 GB, downloaded on
first run from HuggingFace Hub).

The model and processor are loaded once at module import time so that
subsequent requests pay no startup cost.
"""

import logging
import numpy as np
import soundfile as sf
import torch
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

logger = logging.getLogger(__name__)

_MODEL_ID = "nguyenvulebinh/wav2vec2-base-vietnamese-250h"
_SAMPLE_RATE = 16_000

logger.info("Loading wav2vec2 model '%s' …", _MODEL_ID)
_processor = Wav2Vec2Processor.from_pretrained(_MODEL_ID)
_model = Wav2Vec2ForCTC.from_pretrained(_MODEL_ID)
_model.eval()
logger.info("wav2vec2 model loaded.")


def infer(wav_path: str):
    """Chạy model một lần trên WAV 16 kHz mono.

    Returns:
        (log_probs, transcription, confidence)
        log_probs: tensor (T, vocab) — log-xác suất từng ký tự ở từng khung, dùng cho chấm có ràng buộc (CTC).
        transcription: chữ model tự đoán (greedy decode).
        confidence: xác suất trung bình của ký tự được chọn ở các khung không rỗng (0‒1).
    """
    audio, sr = sf.read(wav_path, dtype='float32')
    if sr != _SAMPLE_RATE:
        raise ValueError(
            f"Expected {_SAMPLE_RATE} Hz audio, got {sr} Hz. "
            "Pre-process with pydub before calling transcribe()."
        )

    # Mono: average channels if stereo
    if audio.ndim > 1:
        audio = audio.mean(axis=1)

    inputs = _processor(
        audio,
        sampling_rate=_SAMPLE_RATE,
        return_tensors="pt",
        padding=True,
    )

    with torch.no_grad():
        logits = _model(**inputs).logits  # (1, T, vocab)

    # Greedy decode
    predicted_ids = torch.argmax(logits, dim=-1)
    transcription = _processor.batch_decode(predicted_ids)[0].strip().lower()

    # Confidence: mean prob of top token at each non-blank frame
    log_probs = torch.log_softmax(logits[0].float(), dim=-1)  # (T, vocab)
    top_probs = log_probs.max(dim=-1).values.exp()            # (T,)
    non_blank_mask = predicted_ids[0] != BLANK_ID
    if non_blank_mask.any():
        confidence = float(top_probs[non_blank_mask].mean())
    else:
        confidence = 0.0

    return log_probs, transcription, confidence


def transcribe(wav_path: str) -> tuple[str, float]:
    """Transcribe a 16 kHz mono WAV file -> (transcription_text, confidence_score)."""
    _log_probs, transcription, confidence = infer(wav_path)
    return transcription, confidence


def encode(text: str) -> list[int]:
    """Chữ -> id ký tự của model (khoảng trắng -> '|')."""
    return _processor.tokenizer(text).input_ids


BLANK_ID = _processor.tokenizer.pad_token_id
UNK_ID = _processor.tokenizer.unk_token_id
