"""Tiếng Việt: tách / ghép một tiếng (âm đầu + vần + thanh) và sinh biến thể để chấm có ràng buộc.

Âm đầu được chuẩn hóa theo âm (không theo chữ): c/k → "c", g/gh → "g", ng/ngh → "ng".
Khi ghép lại, chính tả được sửa tự động (k trước i/e/ê/y, gh/ngh trước i/e/ê, gi + i → gi…)
và dấu thanh được đặt theo quy tắc kiểu cũ ("hòa", "thủy"), để mọi chuỗi đưa vào model
(từ chuẩn lẫn biến thể) được viết theo cùng một cách.
"""
import unicodedata

TONE_MARKS = {"̀": "huyen", "́": "sac", "̃": "nga", "̉": "hoi", "̣": "nang"}
TONE_TO_MARK = {name: mark for mark, name in TONE_MARKS.items()}
TONES = ("ngang", "huyen", "sac", "hoi", "nga", "nang")
STOP_FINALS = ("p", "t", "c", "ch")  # tiếng tận cùng bằng âm tắc chỉ mang sắc hoặc nặng
STOP_TONES = ("sac", "nang")

VOWELS = set("aăâeêioôơuưy")
SPECIAL_VOWELS = set("ăâêôơư")  # nguyên âm có mũ / móc / trăng: dấu thanh ưu tiên đặt ở đây

# Âm đầu dạng chữ, dài trước ngắn sau để khớp đúng
_SPELLED_INITIALS = (
    "ngh", "ng", "gh", "gi", "qu", "ch", "kh", "nh", "ph", "th", "tr",
    "b", "c", "d", "đ", "g", "h", "k", "l", "m", "n", "p", "r", "s", "t", "v", "x",
)
_CANONICAL = {"k": "c", "gh": "g", "ngh": "ng"}
# Âm đầu dùng để sinh biến thể ("" = không có âm đầu)
INITIALS = (
    "", "b", "c", "ch", "d", "đ", "g", "gi", "h", "kh", "l", "m", "n", "ng", "nh",
    "p", "ph", "r", "s", "t", "th", "tr", "v", "x",
)
FINAL_CONSONANTS = ("", "m", "n", "ng", "nh", "p", "t", "c", "ch")
_VOWEL_FAMILIES = ("aăâ", "eê", "oôơ", "uư", "iy")


def strip_tone(text: str) -> tuple[str, str]:
    """('mèo') -> ('meo', 'huyen')."""
    tone = "ngang"
    kept = []
    for ch in unicodedata.normalize("NFD", text):
        if ch in TONE_MARKS:
            tone = TONE_MARKS[ch]
        else:
            kept.append(ch)
    return unicodedata.normalize("NFC", "".join(kept)), tone


def parse_syllable(syllable: str) -> tuple[str, str, str]:
    """Một tiếng -> (âm đầu chuẩn hóa, vần không dấu thanh, thanh)."""
    base, tone = strip_tone(syllable.strip().lower())
    initial = ""
    for spelled in _SPELLED_INITIALS:
        if base.startswith(spelled):
            initial = spelled
            break
    rhyme = base[len(initial):]
    if initial == "gi" and not any(ch in VOWELS for ch in rhyme):
        rhyme = "i" + rhyme  # "gì", "gìn": chữ i vừa thuộc âm đầu vừa là nguyên âm của vần
    if initial == "qu" and not rhyme:
        initial, rhyme = "c", "u"  # trường hợp lạ, để không rỗng vần
    return _CANONICAL.get(initial, initial), rhyme, tone


def _split_rhyme(rhyme: str) -> tuple[str, str]:
    """'oan' -> ('oa', 'n'): cụm nguyên âm đầu vần và phần phụ âm cuối."""
    i = 0
    while i < len(rhyme) and rhyme[i] in VOWELS:
        i += 1
    return rhyme[:i], rhyme[i:]


def _tone_index(cluster: str, final: str) -> int:
    if "ươ" in cluster:
        return cluster.index("ơ")
    for index, ch in enumerate(cluster):
        if ch in SPECIAL_VOWELS:
            return index
    if final or len(cluster) == 1:
        return len(cluster) - 1
    if len(cluster) == 2:
        return 0
    return 1


def _apply_tone(rhyme: str, tone: str) -> str:
    if tone == "ngang" or not rhyme:
        return rhyme
    cluster, final = _split_rhyme(rhyme)
    if not cluster:
        return rhyme
    index = _tone_index(cluster, final)
    marked = unicodedata.normalize("NFC", unicodedata.normalize("NFD", cluster[index]) + TONE_TO_MARK[tone])
    return cluster[:index] + marked + cluster[index + 1:] + final


def _spell_initial(initial: str, rhyme: str) -> tuple[str, str]:
    first = rhyme[:1]
    if initial == "c":
        return ("k" if first in ("i", "e", "ê", "y") else "c"), rhyme
    if initial == "g":
        return ("gh" if first in ("i", "e", "ê") else "g"), rhyme
    if initial == "ng":
        return ("ngh" if first in ("i", "e", "ê") else "ng"), rhyme
    if initial == "gi" and first == "i":
        return "g", rhyme  # gi + in -> gin
    return initial, rhyme


def compose(initial: str, rhyme: str, tone: str) -> str:
    """(âm đầu, vần, thanh) -> chữ viết chuẩn, vd ('c', 'eo', 'huyen') -> 'kèo'."""
    spelled, rhyme = _spell_initial(initial, rhyme)
    return spelled + _apply_tone(rhyme, tone)


def canonical(syllable: str) -> str:
    """Viết lại một tiếng theo cùng quy tắc với các biến thể (vd 'hoà' -> 'hòa')."""
    return compose(*parse_syllable(syllable))


def tone_variants(initial: str, rhyme: str) -> tuple[str, ...]:
    _cluster, final = _split_rhyme(rhyme)
    return STOP_TONES if final in STOP_FINALS else TONES


def initial_variants(initial: str, rhyme: str) -> list[str]:
    options = list(INITIALS)
    if initial and initial not in options:  # "qu"
        options.append(initial)
    return options


def rhyme_variants(rhyme: str) -> list[str]:
    """Một chỗ khác so với vần chuẩn: đổi một nguyên âm cùng nhóm, hoặc đổi / bỏ phụ âm cuối."""
    cluster, final = _split_rhyme(rhyme)
    variants = {rhyme}
    for index, ch in enumerate(cluster):
        for family in _VOWEL_FAMILIES:
            if ch in family:
                for other in family:
                    variants.add(cluster[:index] + other + cluster[index + 1:] + final)
    if cluster:
        for other_final in FINAL_CONSONANTS:
            variants.add(cluster + other_final)
    return sorted(variants)
