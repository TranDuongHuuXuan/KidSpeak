"""Chấm phát âm có ràng buộc (constrained / GOP-style) bằng CTC trên wav2vec2.

Cách cũ (scoring_engine): để model tự "đoán chữ" rồi so chữ → model đoán sai là chấm sai.
Cách này không để model đoán tự do. Với từng tiếng và từng thành phần (âm đầu, vần, thanh),
sinh các phương án cạnh tranh (đổi đúng một thành phần), rồi tính xác suất model gán cho
TỪNG chuỗi bằng CTC loss trên cùng một bản ghi:

    P(đúng | bản ghi) = softmax(-NLL)[từ chuẩn]   trên tập {từ chuẩn} ∪ {các biến thể}

Thành phần đúng khi từ chuẩn thắng; xác suất thắng là điểm thành phần (0‒1).
Thêm "độ khớp" (presence): so log-xác suất của từ chuẩn với đường tốt nhất model tự chọn —
bé đọc một từ khác hẳn hoặc im lặng thì độ khớp thấp và điểm bị kéo xuống.

Kết quả trả về cùng dạng với scoring_engine.score() để backend không phải đổi.
"""
import math
import os
import re
from collections.abc import Callable, Sequence

import torch
import torch.nn.functional as F

from .tone_evidence import tone_pitch_evidence
from .vn_syllable import (
    canonical,
    compose,
    initial_variants,
    parse_syllable,
    rhyme_variants,
    tone_variants,
)

# Cùng tỉ trọng với scoring_engine: (có âm đầu, có vần) -> trọng số
WEIGHTS = {
    (True, True): {"initial": 30, "rhyme": 40, "tone": 30},
    (False, True): {"initial": 0, "rhyme": 60, "tone": 40},
    (True, False): {"initial": 50, "rhyme": 0, "tone": 50},
    (False, False): {"initial": 0, "rhyme": 0, "tone": 100},
}
# Độ khớp: (logP(từ chuẩn) − logP(đường tốt nhất)) / số ký tự. Hiệu chỉnh trên 146 audio mẫu:
# 90% bản đọc đúng có độ khớp ≥ −1,78; 90% bản đọc từ khác hẳn ≤ −5,05.
# → hệ số độ khớp tuyến tính: ≥ PRESENCE_FULL được trọn, ≤ PRESENCE_ZERO bằng 0.
PRESENCE_FULL = -2.0
PRESENCE_ZERO = -5.0
PRESENCE_ACCEPT = 0.5  # hệ số dưới ngưỡng: coi như bé không đọc từ cần đọc
# Chỉ báo lỗi một thành phần khi xác suất của đáp án đúng < ngưỡng này (cho bé hưởng lợi khi
# model còn phân vân). Quét trên 146 audio mẫu: 0,25 giảm báo nhầm 51% → ~31%, vẫn bắt ~92% lỗi.
ERROR_THRESHOLD = float(os.getenv("SCORING_ERROR_THRESHOLD", "0.25"))
# Quy đổi xác suất → điểm thành phần: từ ngưỡng này trở lên được trọn điểm, thấp hơn giảm tuyến tính.
# Trên 146 audio mẫu: đọc đúng TB 86 điểm, sai một thành phần ~62, đọc từ khác ~1.
FULL_CREDIT_AT = float(os.getenv("SCORING_FULL_CREDIT_AT", "0.5"))


def credit(p_target: float) -> float:
    return min(1.0, p_target / FULL_CREDIT_AT)


# Trọng số của bằng chứng cao độ (F0) khi chấm thanh: log P = log P_wav2vec2 + w · log P_cao_độ.
# 0 = tắt. Giá trị mặc định chọn bằng kiểm định chéo (tools/train_tone_model.py).
PITCH_WEIGHT = float(os.getenv("SCORING_PITCH_WEIGHT", "0.6"))

_INF_NLL = 1e6


class UnsupportedTextError(ValueError):
    """Từ chuẩn có ký tự model không biết (chữ nước ngoài, ký hiệu…) → dùng cách chấm cũ."""


def tokenize_words(text: str) -> list[str]:
    cleaned = re.sub(r"[^\w\s]", " ", text.lower(), flags=re.UNICODE)
    return [w for w in cleaned.split() if w]


class ConstrainedScorer:
    def __init__(self, encode: Callable[[str], list[int]], blank_id: int, unk_id: int | None = None):
        self.encode = encode
        self.blank_id = blank_id
        self.unk_id = unk_id

    # ── CTC: NLL của nhiều chuỗi trên cùng một bản ghi ──────────────────────
    def nll(self, log_probs: torch.Tensor, texts: Sequence[str]) -> list[float]:
        targets = [self.encode(text) for text in texts]
        frames = log_probs.shape[0]
        batch = len(targets)
        stacked = log_probs.unsqueeze(1).expand(frames, batch, log_probs.shape[1])
        flat = torch.tensor([i for t in targets for i in t], dtype=torch.long)
        lengths = torch.tensor([len(t) for t in targets], dtype=torch.long)
        losses = F.ctc_loss(
            stacked, flat, torch.full((batch,), frames, dtype=torch.long), lengths,
            blank=self.blank_id, reduction="none", zero_infinity=False,
        )
        return [float(x) if math.isfinite(float(x)) else _INF_NLL for x in losses]

    # ── Một thành phần của một tiếng ─────────────────────────────────────────
    def _component(self, log_probs, words: list[str], index: int, target_value: str,
                   candidates: Sequence[str], build: Callable[[str], str],
                   extra_evidence: dict[str, float] | None = None, extra_weight: float = 0.0) -> dict:
        texts: dict[str, str] = {}
        for value in [target_value, *candidates]:
            text = " ".join(words[:index] + [build(value)] + words[index + 1:])
            texts.setdefault(text, value)  # nhiều giá trị cho cùng chữ viết → giữ giá trị đầu
        ordered = list(texts.items())
        nlls = self.nll(log_probs, [text for text, _ in ordered])
        scores = torch.tensor([-n for n in nlls])
        if extra_evidence and extra_weight > 0:
            # Kết hợp bằng chứng khác (cao độ giọng cho thanh điệu): cộng log-xác suất có trọng số
            ctc_log = torch.log_softmax(scores, dim=0)
            extra = torch.tensor([math.log(max(extra_evidence.get(value, 1.0 / len(ordered)), 1e-6))
                                  for _, value in ordered])
            scores = ctc_log + extra_weight * extra
        posterior = torch.softmax(scores, dim=0)
        target_text = next(text for text, value in ordered if value == target_value)
        target_pos = [text for text, _ in ordered].index(target_text)
        best_pos = int(torch.argmax(posterior))
        p_target = float(posterior[target_pos])
        ok = best_pos == target_pos or p_target >= ERROR_THRESHOLD
        return {
            "p_target": p_target,
            "best": target_value if ok else ordered[best_pos][1],
            "ok": ok,
            "posterior": {value: float(posterior[i]) for i, (_, value) in enumerate(ordered)},
        }

    # ── Cả từ / cụm từ ───────────────────────────────────────────────────────
    def score(self, log_probs: torch.Tensor, target_word: str, transcription: str = "",
              audio=None, sample_rate: int = 16000) -> dict:
        """audio (mảng mẫu 16 kHz, tùy chọn): có thì đo cao độ giọng để chấm thanh điệu chính xác hơn."""
        raw_words = tokenize_words(target_word)
        if not raw_words:
            raise UnsupportedTextError("Từ chuẩn rỗng.")
        parsed = [parse_syllable(w) for w in raw_words]
        words = [canonical(w) for w in raw_words]
        target_text = " ".join(words)
        ids = self.encode(target_text)
        if not ids or (self.unk_id is not None and self.unk_id in ids):
            raise UnsupportedTextError(f"Model không biết ký tự trong “{target_word}”.")

        # Độ khớp chung: từ chuẩn so với đường tốt nhất model tự chọn
        nll_target = self.nll(log_probs, [target_text])[0]
        best_path = float(log_probs.max(dim=-1).values.sum())
        gop = (-nll_target - best_path) / max(1, len(ids))
        presence = min(1.0, max(0.0, (gop - PRESENCE_ZERO) / (PRESENCE_FULL - PRESENCE_ZERO)))

        # Bằng chứng cao độ cho thanh điệu (mỗi tiếng: {thanh: xác suất} hoặc None)
        pitch_evidence = [None] * len(words)
        if audio is not None and PITCH_WEIGHT > 0:
            pitch_evidence = tone_pitch_evidence(
                audio, sample_rate, log_probs, words, self.encode, self.blank_id,
                [tone_variants(initial, rhyme) for initial, rhyme, _tone in parsed],
            )

        per_word = []
        total_max = total_got = 0.0
        any_initial = any_rhyme = any_tone = False
        for i, (initial, rhyme, tone) in enumerate(parsed):
            weights = WEIGHTS[(bool(initial), bool(rhyme))]
            res_initial = (
                self._component(log_probs, words, i, initial, initial_variants(initial, rhyme),
                                lambda v, r=rhyme, t=tone: compose(v, r, t))
                if weights["initial"] else {"p_target": 1.0, "best": initial, "ok": True}
            )
            res_rhyme = (
                self._component(log_probs, words, i, rhyme, rhyme_variants(rhyme),
                                lambda v, a=initial, t=tone: compose(a, v, t))
                if weights["rhyme"] else {"p_target": 1.0, "best": rhyme, "ok": True}
            )
            res_tone = self._component(log_probs, words, i, tone, tone_variants(initial, rhyme),
                                       lambda v, a=initial, r=rhyme: compose(a, r, v),
                                       extra_evidence=pitch_evidence[i], extra_weight=PITCH_WEIGHT)

            c_initial, c_rhyme, c_tone = (credit(r["p_target"]) for r in (res_initial, res_rhyme, res_tone))
            got = weights["initial"] * c_initial + weights["rhyme"] * c_rhyme + weights["tone"] * c_tone
            word_max = sum(weights.values())
            total_max += word_max
            total_got += got
            loi_dau, loi_van, loi_thanh = not res_initial["ok"], not res_rhyme["ok"], not res_tone["ok"]
            any_initial |= loi_dau
            any_rhyme |= loi_van
            any_tone |= loi_thanh
            per_word.append({
                "tu_chuan": words[i],
                "tu_doc": compose(res_initial["best"], res_rhyme["best"], res_tone["best"]),
                "am_dau_chuan": initial, "am_dau_doc": res_initial["best"],
                "van_chuan": rhyme, "van_doc": res_rhyme["best"],
                "thanh_chuan": tone, "thanh_doc": res_tone["best"],
                "loi_am_dau": loi_dau, "loi_van": loi_van, "loi_thanh_dieu": loi_thanh,
                "diem_am_dau": round(100 * c_initial) if weights["initial"] else None,
                "diem_van": round(100 * c_rhyme) if weights["rhyme"] else None,
                "diem_thanh": round(100 * c_tone),
                "xac_suat": {"am_dau": round(res_initial["p_target"], 3), "van": round(res_rhyme["p_target"], 3),
                             "thanh": round(res_tone["p_target"], 3)},
                "diem_tu": round(got * presence, 1),
                "diem_toi_da_tu": word_max,
            })

        raw = 100 * total_got / max(1.0, total_max)
        diem = int(round(raw * presence))

        if presence >= PRESENCE_ACCEPT:
            # Bé đã đọc đúng từ cần đọc (có thể sai vài thành phần): hiển thị phương án thắng
            heard_text = " ".join(item["tu_doc"] for item in per_word)
        else:
            # Độ khớp thấp: bé đọc từ khác hẳn / im lặng → cờ lỗi theo chữ model nghe tự do
            heard_text = transcription.strip()
            heard_words = tokenize_words(heard_text)
            any_initial = any_rhyme = any_tone = False
            for i, item in enumerate(per_word):
                h_initial, h_rhyme, h_tone = parse_syllable(heard_words[i]) if i < len(heard_words) else ("", "", "")
                item.update({
                    "tu_doc": heard_words[i] if i < len(heard_words) else "",
                    "am_dau_doc": h_initial, "van_doc": h_rhyme, "thanh_doc": h_tone or "ngang",
                    "loi_am_dau": bool(item["am_dau_chuan"]) and h_initial != item["am_dau_chuan"],
                    "loi_van": bool(item["van_chuan"]) and h_rhyme != item["van_chuan"],
                    "loi_thanh_dieu": h_tone != item["thanh_chuan"] or not h_rhyme,
                })
                any_initial |= item["loi_am_dau"]
                any_rhyme |= item["loi_van"]
                any_tone |= item["loi_thanh_dieu"]

        first = per_word[0]
        return {
            "van_ban_nhan_dien": heard_text,
            "nhan_dien_tu_do": transcription.strip(),
            "tu_chuan": target_word,
            "diem": max(0, min(100, diem)),
            "diem_tin_cay": round(presence, 4),
            "loi_am_dau": any_initial,
            "loi_van": any_rhyme,
            "loi_thanh_dieu": any_tone,
            "phuong_phap": "rang_buoc_ctc",
            "chi_tiet": {
                "am_dau_chuan": first["am_dau_chuan"], "am_dau_doc": first["am_dau_doc"],
                "van_chuan": first["van_chuan"], "van_doc": first["van_doc"],
                "thanh_chuan": first["thanh_chuan"], "thanh_doc": first["thanh_doc"],
                "raw_score": round(raw, 1),
                "do_khop": round(gop, 3),
                "dung_cao_do": any(e for e in pitch_evidence),
                "so_tu_muc_tieu": len(words),
                "theo_tu": per_word,
            },
        }
