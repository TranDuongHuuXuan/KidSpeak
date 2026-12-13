"""Tách tiếng Việt thành âm đầu + vần + thanh để hướng dẫn bé phát âm.

Quy tắc đánh vần được chép NGUYÊN từ ``text-to-speech/app.py`` (hàm
``spell_word_steps``) để phần hướng dẫn trên giao diện khớp với file audio
đánh vần mà TTS service sinh ra: "mèo" → mờ, eo, meo, huyền, mèo.

Khóa thanh điệu (``ngang/huyen/sac/hoi/nga/nang``) trùng với AI service
(``ai/app/services/vn_syllable.py``) để sau này ghép với kết quả chấm điểm.
"""

from __future__ import annotations

import unicodedata

# ── Bảng quy tắc (giống text-to-speech/app.py) ──────────────────────────────

ONSETS = {
    "ngh": "ngờ", "ng": "ngờ", "nh": "nhờ", "kh": "khờ", "ph": "phờ",
    "th": "thờ", "tr": "trờ", "ch": "chờ", "gh": "gờ", "gi": "giờ", "qu": "quờ",
    "b": "bờ", "c": "cờ", "d": "dờ", "đ": "đờ", "g": "gờ", "h": "hờ", "k": "cờ",
    "l": "lờ", "m": "mờ", "n": "nờ", "p": "pờ", "r": "rờ", "s": "sờ", "t": "tờ",
    "v": "vờ", "x": "xờ",
}
CODAS = {"ch": "chờ", "ng": "ngờ", "nh": "nhờ", "c": "cờ", "m": "mờ", "n": "nờ", "p": "pờ", "t": "tờ"}
VOWELS = {
    "a": "a", "ă": "ă", "â": "â", "e": "e", "ê": "ê", "i": "i", "o": "o",
    "ô": "ô", "ơ": "ơ", "u": "u", "ư": "ư", "y": "i",
}
STOP_CODAS = {"c", "ch", "p", "t"}
VOWEL_CHARS = set(VOWELS)
ONSETS_BY_LENGTH = sorted(ONSETS, key=len, reverse=True)

# Dấu thanh dạng tổ hợp (NFD) → (khóa ASCII, tên tiếng Việt)
_TONE_MARKS = {
    "̀": ("huyen", "huyền"),
    "́": ("sac", "sắc"),
    "̉": ("hoi", "hỏi"),
    "̃": ("nga", "ngã"),
    "̣": ("nang", "nặng"),
}
TONE_LABELS = {
    "ngang": "ngang", "huyen": "huyền", "sac": "sắc",
    "hoi": "hỏi", "nga": "ngã", "nang": "nặng",
}


# ── Hàm cơ bản ──────────────────────────────────────────────────────────────

def _nfc_lower(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip().lower()


def remove_tone(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if ch not in _TONE_MARKS)
    return unicodedata.normalize("NFC", stripped)


def get_tone(text: str) -> str:
    """Khóa thanh điệu ASCII: ngang/huyen/sac/hoi/nga/nang."""
    for ch in unicodedata.normalize("NFD", text):
        if ch in _TONE_MARKS:
            return _TONE_MARKS[ch][0]
    return "ngang"


def split_rhyme(rhyme: str):
    index = 0
    while index < len(rhyme) and rhyme[index] in VOWEL_CHARS:
        index += 1
    nucleus, coda = rhyme[:index], rhyme[index:]
    if not nucleus or (coda and coda not in CODAS):
        return None
    return nucleus, coda


def split_vietnamese_syllable(word: str):
    """Trả về (âm đầu theo bảng ONSETS, vần không dấu, vần có dấu) hoặc None.

    Giống TTS: với "gì"/"giếng" khóa âm đầu vẫn là "gi" (đọc "giờ") nhưng vần
    giữ lại chữ i ("ì", "iêng").
    """
    word = _nfc_lower(word)
    plain = remove_tone(word)
    onset = next((item for item in ONSETS_BY_LENGTH if plain.startswith(item)), "")
    start = len(onset)
    # "gi" + vần bắt đầu bằng ê hoặc không còn nguyên âm (gì, gìn, giếng):
    # chữ i thuộc về vần, âm đầu chỉ là "g".
    if onset == "gi" and (plain[2:].startswith("ê") or not any(ch in VOWEL_CHARS for ch in plain[2:])):
        start = 1
    rhyme, rhyme_toned = plain[start:], word[start:]
    if split_rhyme(rhyme) is None:
        return None
    return onset, rhyme, rhyme_toned


def spell_word_steps(word: str) -> list[str]:
    """Các bước đánh vần, giống hệt audio đánh vần của TTS service."""
    parsed = split_vietnamese_syllable(word)
    if not parsed:
        return [word]
    onset, rhyme, rhyme_toned = parsed
    nucleus, coda = split_rhyme(rhyme)
    syllable = _nfc_lower(word)
    base_syllable = remove_tone(syllable)
    tone = get_tone(syllable)
    steps: list[str] = []
    if onset:
        steps.append(ONSETS[onset])
        steps.append(rhyme_toned if coda in STOP_CODAS else rhyme)
    elif coda and len(nucleus) == 1:
        steps.extend([VOWELS[nucleus], CODAS[coda]])
    if coda in STOP_CODAS:
        steps.append(syllable)
    else:
        steps.append(base_syllable)
        if tone != "ngang":
            steps.extend([TONE_LABELS[tone], syllable])
    return steps


# ── API dùng cho backend ────────────────────────────────────────────────────

def analyze_syllable(text: str) -> dict:
    """Phân tích 1 tiếng. ``valid=False`` khi không đúng cấu trúc tiếng Việt."""
    syllable = _nfc_lower(text)
    parsed = split_vietnamese_syllable(syllable)
    if not parsed:
        return {
            "text": syllable,
            "valid": False,
            "initial": None,
            "initial_name": None,
            "rhyme": None,
            "rhyme_toned": None,
            "rhyme_spoken": None,
            "base": None,
            "tone": None,
            "tone_name": None,
            "spelling": [syllable],
        }
    onset, rhyme, rhyme_toned = parsed
    tone = get_tone(syllable)
    plain = remove_tone(syllable)
    return {
        "text": syllable,
        "valid": True,
        # Chữ cái âm đầu đúng như viết (gì → "g", vần "ì"); tên đọc theo TTS.
        "initial": plain[: len(plain) - len(rhyme)],
        "initial_name": ONSETS.get(onset) if onset else None,
        "rhyme": rhyme,
        "rhyme_toned": rhyme_toned,
        # Cách đọc vần khi đánh vần: vần có âm cuối c/ch/p/t đọc kèm thanh (học → "ọc").
        "rhyme_spoken": rhyme_toned if split_rhyme(rhyme)[1] in STOP_CODAS else rhyme,
        "base": remove_tone(syllable),
        "tone": tone,
        "tone_name": TONE_LABELS[tone],
        "spelling": spell_word_steps(syllable),
    }


def analyze_word(word: str) -> list[dict]:
    """Tách một từ (có thể nhiều tiếng, ví dụ "con mèo") thành danh sách tiếng."""
    return [analyze_syllable(part) for part in _nfc_lower(word).split() if part]


def analysis_warnings(syllables: list[dict]) -> list[str]:
    return [
        f'"{item["text"]}" không phải tiếng Việt chuẩn — bé sẽ chỉ nghe đọc cả tiếng, không có phần đánh vần.'
        for item in syllables
        if not item["valid"]
    ]
