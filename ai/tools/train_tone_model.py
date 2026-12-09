"""Học bộ nhận diện thanh điệu từ cao độ giọng và chọn trọng số kết hợp với wav2vec2.

Đầu vào: manifest.json = [{"id", "word", "path"}] — audio đọc đúng từ "word" (nhãn thanh lấy từ chữ viết).

Các bước:
  1. Mỗi audio: wav2vec2 (1 lần) → căn chỉnh CTC → F0 → đặc trưng từng tiếng + xác suất thanh theo wav2vec2.
  2. Kiểm định chéo leave-one-word-out: mỗi từ được đánh giá bằng mô hình học từ các từ CÒN LẠI.
  3. Quét trọng số w trong log P = log P_wav2vec2 + w·log P_cao_độ, báo cáo:
       - báo nhầm: tiếng đọc đúng thanh nhưng bị báo sai thanh
       - phát hiện: với mỗi thanh sai có thể (từ chuẩn khác thanh), có báo lỗi không
  4. Học lại trên toàn bộ dữ liệu → app/services/tone_model.json

Chạy (trong thư mục ai):
    py -3.14 -m tools.train_tone_model <manifest.json> [--cache dac_trung.json]
"""
import argparse
import json
import math
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

from app.services.constrained_scoring import ERROR_THRESHOLD, ConstrainedScorer, tokenize_words
from app.services.tone_pitch import FEATURE_NAMES, MODEL_PATH, ToneClassifier
from app.services.vn_syllable import TONES, canonical, compose, parse_syllable, tone_variants

WEIGHTS = (0.0, 0.3, 0.6, 1.0, 1.5)


def to_wav16k(source: str, workdir: str) -> str:
    target = str(Path(workdir) / (Path(source).stem + ".16k.wav"))
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", source,
                    "-ac", "1", "-ar", "16000", target], check=True)
    return target


def extract(manifest_path: str) -> list[dict]:
    from app.services import stt_service
    from app.services.tone_evidence import syllable_pitch_features

    scorer = ConstrainedScorer(stt_service.encode, stt_service.BLANK_ID, stt_service.UNK_ID)
    items = json.load(open(manifest_path, encoding="utf-8"))
    rows = []
    with tempfile.TemporaryDirectory() as workdir:
        for n, item in enumerate(items, 1):
            word = unicodedata.normalize("NFC", item["word"].strip().lower())
            words = [canonical(w) for w in tokenize_words(word)]
            wav = to_wav16k(item["path"], workdir)
            log_probs, _text, _conf = stt_service.infer(wav)
            audio, sr = sf.read(wav)
            features = syllable_pitch_features(audio, sr, log_probs, words, stt_service.encode, stt_service.BLANK_ID)
            for i, w in enumerate(words):
                initial, rhyme, tone = parse_syllable(w)
                ctc = scorer._component(log_probs, words, i, tone, tone_variants(initial, rhyme),
                                        lambda v, a=initial, r=rhyme: compose(a, r, v))["posterior"]
                feature = features[i] if features is not None else None
                rows.append({
                    "word_id": item["id"], "word": word, "syllable": w, "tone": tone,
                    "candidates": list(tone_variants(initial, rhyme)),
                    "ctc": ctc,
                    "feature": None if feature is None else [float(x) for x in feature],
                })
            print(f"\r{n}/{len(items)}", end="", file=sys.stderr)
    print(file=sys.stderr)
    return rows


def fuse(ctc: dict, pitch: dict | None, weight: float) -> dict:
    values = list(ctc)
    scores = []
    for v in values:
        s = math.log(max(ctc[v], 1e-12))
        if pitch and weight > 0:
            s += weight * math.log(max(pitch.get(v, 1.0 / len(values)), 1e-6))
        scores.append(s)
    top = max(scores)
    exp = [math.exp(s - top) for s in scores]
    total = sum(exp)
    return {v: e / total for v, e in zip(values, exp)}


def flagged(posterior: dict, target: str) -> bool:
    best = max(posterior, key=posterior.get)
    return not (best == target or posterior.get(target, 0.0) >= ERROR_THRESHOLD)


def evaluate(rows: list[dict]) -> dict:
    usable = [r for r in rows if r["feature"] is not None]
    by_word = sorted({r["word_id"] for r in usable})
    pitch_post = {}
    correct_pitch = 0
    for word_id in by_word:  # leave-one-word-out
        train = [r for r in usable if r["word_id"] != word_id]
        model = ToneClassifier.fit([np.array(r["feature"]) for r in train], [r["tone"] for r in train])
        for idx, r in enumerate(rows):
            if r["word_id"] == word_id and r["feature"] is not None:
                post = model.posterior(np.array(r["feature"]), r["candidates"])
                pitch_post[idx] = post
                if post and max(post, key=post.get) == r["tone"]:
                    correct_pitch += 1

    report = {
        "so_tieng": len(rows),
        "so_tieng_do_duoc_cao_do": len(usable),
        "phan_bo_thanh": {t: sum(r["tone"] == t for r in rows) for t in TONES},
        "chi_dung_cao_do_doan_dung_thanh_%": round(100 * correct_pitch / max(1, len(usable)), 1),
        "theo_trong_so": {},
    }
    for weight in WEIGHTS:
        false_alarm = detect = detect_total = right = 0
        for idx, r in enumerate(rows):
            post = fuse(r["ctc"], pitch_post.get(idx), weight)
            false_alarm += flagged(post, r["tone"])
            right += max(post, key=post.get) == r["tone"]
            for wrong in r["candidates"]:
                if wrong != r["tone"]:
                    detect_total += 1
                    detect += flagged(post, wrong)
        report["theo_trong_so"][str(weight)] = {
            "bao_nham_thanh_%": round(100 * false_alarm / len(rows), 1),
            "phat_hien_sai_thanh_%": round(100 * detect / max(1, detect_total), 1),
            "doan_dung_thanh_%": round(100 * right / len(rows), 1),
        }
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest")
    parser.add_argument("--cache", default=None, help="Lưu / đọc lại đặc trưng để khỏi chạy model lần nữa")
    parser.add_argument("--weight", type=float, default=None, help="Trọng số ghi vào báo cáo (mặc định: tốt nhất)")
    args = parser.parse_args()

    if args.cache and Path(args.cache).exists():
        rows = json.load(open(args.cache, encoding="utf-8"))
    else:
        rows = extract(args.manifest)
        if args.cache:
            json.dump(rows, open(args.cache, "w", encoding="utf-8"), ensure_ascii=False)

    report = evaluate(rows)
    print(json.dumps(report, ensure_ascii=False, indent=2))

    usable = [r for r in rows if r["feature"] is not None]
    model = ToneClassifier.fit([np.array(r["feature"]) for r in usable], [r["tone"] for r in usable])
    MODEL_PATH.write_text(json.dumps({
        "mo_ta": "Gaussian Naive Bayes nhận diện thanh từ cao độ giọng; học bằng tools/train_tone_model.py",
        "so_tieng_hoc": len(usable),
        "dac_trung": list(FEATURE_NAMES),
        "danh_gia_kiem_dinh_cheo": report,
        "model": model.to_dict(),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Đã ghi {MODEL_PATH}", file=sys.stderr)


if __name__ == "__main__":
    main()
