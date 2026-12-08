"""Bộ nhận dạng giả cho test: thay wav2vec2 bằng ma trận log-xác suất dựng sẵn.

FakeEngine(spoken="con meo") giả như bản ghi đọc đúng chuỗi "con meo": mỗi ký tự chiếm 2 khung
với xác suất cao, xen giữa là khung rỗng (blank). Cùng giao diện với app.services.stt_service:
infer(), encode(), BLANK_ID, UNK_ID.
"""
import unicodedata

import torch

_LETTERS = (
    "abcdefghijklmnopqrstuvwxyzđ"
    "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ"
)
VOCAB = ["<pad>", "<unk>", "|", *_LETTERS]
IDS = {ch: i for i, ch in enumerate(VOCAB)}


class FakeEngine:
    BLANK_ID = IDS["<pad>"]
    UNK_ID = IDS["<unk>"]

    def __init__(self, spoken: str, confidence: float = 0.9):
        self.spoken = unicodedata.normalize("NFC", spoken)
        self.confidence = confidence
        self.calls = []

    def encode(self, text: str) -> list[int]:
        return [IDS["|"] if ch == " " else IDS.get(ch, self.UNK_ID) for ch in unicodedata.normalize("NFC", text)]

    def log_probs_for(self, text: str) -> torch.Tensor:
        frames = []
        low = -5.0  # xác suất ký tự khác: đủ thấp để phân biệt, không quá cứng như model giả lý tưởng
        for token in [self.BLANK_ID] + [t for i in self.encode(text) for t in (i, i, self.BLANK_ID)]:
            row = torch.full((len(VOCAB),), low)
            row[token] = 0.0
            frames.append(torch.log_softmax(row, dim=0))
        return torch.stack(frames)

    def infer(self, wav_path: str):
        self.calls.append(wav_path)
        return self.log_probs_for(self.spoken), self.spoken, self.confidence
