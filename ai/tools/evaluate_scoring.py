"""So sánh cách chấm cũ (so chữ) và cách chấm có ràng buộc (CTC) trên audio thật.

Đầu vào: manifest.json = [{"id", "word", "path"}] (audio đọc mẫu, mỗi file đọc đúng từ "word").
Mỗi audio được chấm với:
  - chính từ đó                     → kỳ vọng điểm cao, không báo lỗi
  - từ chỉ khác THANH ở một tiếng    → kỳ vọng báo lỗi thanh
  - từ chỉ khác ÂM ĐẦU ở một tiếng   → kỳ vọng báo lỗi âm đầu
  - từ chỉ khác VẦN ở một tiếng      → kỳ vọng báo lỗi vần
  - một từ khác hẳn                  → kỳ vọng điểm < 50

Chạy (trong thư mục ai):
    py -3.14 -m tools.evaluate_scoring <manifest.json> [--out ket_qua.json] [--tone-cache dac_trung.json]

--tone-cache (file --cache của tools/train_tone_model.py): thêm cách "ràng buộc + cao độ", trong đó
mỗi từ được chấm bằng bộ phân loại thanh KHÔNG học từ chính từ đó (leave-one-word-out).
"""
import argparse
import json

import numpy as np
import soundfile as sf
import random
import statistics
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

from app.services import stt_service, tone_pitch
from app.services.constrained_scoring import ConstrainedScorer, tokenize_words
from app.services.scoring_engine import score as text_score
from app.services.vn_syllable import compose, parse_syllable, tone_variants

CONFUSABLE_INITIALS = {
    "n": "l", "l": "n", "s": "x", "x": "s", "tr": "ch", "ch": "tr", "d": "r", "r": "d",
    "gi": "d", "v": "d", "b": "m", "m": "b", "c": "t", "t": "c", "th": "t", "h": "kh",
    "kh": "h", "đ": "d", "ng": "nh", "nh": "ng", "ph": "b", "g": "c",
}
FINAL_SWAP = {"ng": "n", "n": "ng", "nh": "n", "t": "c", "c": "t", "ch": "t", "m": "n", "p": "t"}
VOWEL_SWAP = {"a": "ă", "ă": "a", "â": "a", "o": "ô", "ô": "o", "ơ": "o", "e": "ê", "ê": "e",
              "u": "ư", "ư": "u", "i": "ê", "y": "i"}


def to_wav16k(source: str, workdir: str) -> str:
    target = str(Path(workdir) / (Path(source).stem + ".16k.wav"))
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", source,
                    "-ac", "1", "-ar", "16000", target], check=True)
    return target


def replace_syllable(words, index, initial, rhyme, tone):
    return " ".join(words[:index] + [compose(initial, rhyme, tone)] + words[index + 1:])


def make_negatives(word: str, rng: random.Random, all_words: list[str]) -> dict[str, str]:
    words = tokenize_words(word)
    index = rng.randrange(len(words))
    initial, rhyme, tone = parse_syllable(words[index])
    out = {}
    other_tones = [t for t in tone_variants(initial, rhyme) if t != tone]
    if other_tones:
        out["thanh"] = replace_syllable(words, index, initial, rhyme, rng.choice(other_tones))
    if initial and initial in CONFUSABLE_INITIALS:
        out["am_dau"] = replace_syllable(words, index, CONFUSABLE_INITIALS[initial], rhyme, tone)
    final = next((f for f in ("ng", "nh", "ch", "n", "t", "c", "m", "p") if rhyme.endswith(f)), "")
    if final and final in FINAL_SWAP:
        out["van"] = replace_syllable(words, index, initial, rhyme[: -len(final)] + FINAL_SWAP[final], tone)
    elif rhyme and rhyme[0] in VOWEL_SWAP:
        out["van"] = replace_syllable(words, index, initial, VOWEL_SWAP[rhyme[0]] + rhyme[1:], tone)
    first_syllables = {w.split()[0] for w in [word]}
    unrelated = [w for w in all_words if w.split()[0] not in first_syllables and len(w.split()) == len(words)]
    if unrelated:
        out["tu_khac"] = rng.choice(unrelated)
    return out


EXPECTED_FLAG = {"thanh": "loi_thanh_dieu", "am_dau": "loi_am_dau", "van": "loi_van"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest")
    parser.add_argument("--out", default=None)
    parser.add_argument("--seed", type=int, default=6)
    parser.add_argument("--tone-cache", default=None)
    args = parser.parse_args()

    items = json.load(open(args.manifest, encoding="utf-8"))
    for item in items:
        item["word"] = unicodedata.normalize("NFC", item["word"].strip().lower())
    all_words = [i["word"] for i in items]
    rng = random.Random(args.seed)
    scorer = ConstrainedScorer(stt_service.encode, stt_service.BLANK_ID, stt_service.UNK_ID)
    tone_rows = json.load(open(args.tone_cache, encoding="utf-8")) if args.tone_cache else None

    rows = []
    with tempfile.TemporaryDirectory() as workdir:
        for n, item in enumerate(items, 1):
            wav = to_wav16k(item["path"], workdir)
            log_probs, transcription, confidence = stt_service.infer(wav)
            audio, rate = sf.read(wav, dtype="float32")
            if tone_rows is not None:
                train = [r for r in tone_rows if r["word_id"] != item["id"] and r["feature"] is not None]
                tone_pitch._cached = tone_pitch.ToneClassifier.fit(
                    [np.array(r["feature"]) for r in train], [r["tone"] for r in train])
            cases = {"dung": item["word"], **make_negatives(item["word"], rng, all_words)}
            for kind, target in cases.items():
                old = text_score(target, transcription, confidence)
                new = scorer.score(log_probs, target, transcription)
                row = {"audio_word": item["word"], "kind": kind, "target": target,
                       "heard_free": transcription, "old": old, "new": new}
                if tone_rows is not None:
                    row["pitch"] = scorer.score(log_probs, target, transcription, audio=audio, sample_rate=rate)
                rows.append(row)
            print(f"\r{n}/{len(items)}", end="", file=sys.stderr)
    print(file=sys.stderr)

    def summary(method):
        result = {}
        pos = [r[method] for r in rows if r["kind"] == "dung"]
        result["doc_dung"] = {
            "so_mau": len(pos),
            "diem_tb": round(statistics.mean(p["diem"] for p in pos), 1),
            "dat_tu_50": round(100 * sum(p["diem"] >= 50 for p in pos) / len(pos), 1),
            "dat_tu_80": round(100 * sum(p["diem"] >= 80 for p in pos) / len(pos), 1),
            "bao_loi_nham_%": round(100 * sum(p["loi_am_dau"] or p["loi_van"] or p["loi_thanh_dieu"] for p in pos) / len(pos), 1),
        }
        for kind, flag in EXPECTED_FLAG.items():
            neg = [r[method] for r in rows if r["kind"] == kind]
            if neg:
                result[f"sai_{kind}"] = {
                    "so_mau": len(neg),
                    "phat_hien_dung_loi_%": round(100 * sum(p[flag] for p in neg) / len(neg), 1),
                    "diem_tb": round(statistics.mean(p["diem"] for p in neg), 1),
                }
        unrelated = [r[method] for r in rows if r["kind"] == "tu_khac"]
        if unrelated:
            result["tu_khac_han"] = {
                "so_mau": len(unrelated),
                "diem_duoi_50_%": round(100 * sum(p["diem"] < 50 for p in unrelated) / len(unrelated), 1),
                "diem_tb": round(statistics.mean(p["diem"] for p in unrelated), 1),
            }
        return result

    report = {"cach_cu_so_chu": summary("old"), "cach_moi_rang_buoc": summary("new")}
    if tone_rows is not None:
        report["rang_buoc_va_cao_do"] = summary("pitch")
    gops_pos = [r["new"]["chi_tiet"]["do_khop"] for r in rows if r["kind"] == "dung"]
    gops_neg = [r["new"]["chi_tiet"]["do_khop"] for r in rows if r["kind"] == "tu_khac"]
    report["do_khop"] = {
        "doc_dung_p10_p50": [round(sorted(gops_pos)[len(gops_pos) // 10], 2), round(statistics.median(gops_pos), 2)],
        "tu_khac_p50_p90": [round(statistics.median(gops_neg), 2), round(sorted(gops_neg)[len(gops_neg) * 9 // 10], 2)] if gops_neg else None,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.out:
        json.dump({"report": report, "rows": rows}, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
