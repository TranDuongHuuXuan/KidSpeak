"""Trò chơi «Nghe và chọn» (học thử, không cần AI).

Bé nghe một từ rồi chọn hình đúng giữa 2 từ dễ nhầm: n/l, s/x, tr/ch, thanh hỏi/ngã.
Luật chơi, chấm đúng/sai và điểm chạy hoàn toàn trên trình duyệt; backend chỉ cung cấp:

- danh sách cặp từ (cố định, soạn sẵn — mỗi từ là một từ thật, có hình minh họa bằng emoji);
- audio đọc mẫu của từng từ: gọi TTS Service MỘT lần rồi lưu vào MinIO, các lần sau chỉ ký URL.
  Chỉ những từ có trong danh sách mới được tạo audio → không thể dùng endpoint để đọc văn bản tùy ý.
"""
import asyncio
import hashlib
import logging
from dataclasses import dataclass

from app.service.media_storage_service import media_storage_service
from app.service.tts_service import TTSService, TTSServiceError

logger = logging.getLogger(__name__)

_AUDIO_FOLDER = "listen-choose"
_CONTENT_TYPE = "audio/wav"


@dataclass(frozen=True)
class Word:
    key: str     # định danh ASCII, dùng trong URL
    text: str    # từ tiếng Việt được đọc
    emoji: str   # hình minh họa
    meaning: str # gợi nghĩa ngắn cho bé (hiện dưới hình)


@dataclass(frozen=True)
class Group:
    key: str
    title: str
    hint: str    # mẹo phân biệt, hiện khi bé chọn sai


GROUPS: tuple[Group, ...] = (
    Group("n-l", "n hay l", "Âm «n»: đầu lưỡi chạm lợi trên, hơi thoát ra mũi. Âm «l»: đầu lưỡi cong lên, hơi thoát ra hai bên lưỡi."),
    Group("s-x", "s hay x", "Âm «s»: uốn đầu lưỡi lên vòm miệng. Âm «x»: lưỡi để thẳng, hơi thoát ra giữa lưỡi và răng."),
    Group("tr-ch", "tr hay ch", "Âm «tr»: uốn đầu lưỡi lên rồi bật ra. Âm «ch»: mặt lưỡi chạm lợi trên, không uốn lưỡi."),
    Group("hoi-nga", "thanh hỏi hay ngã", "Thanh hỏi (?): giọng đi xuống rồi lên nhẹ, đều hơi. Thanh ngã (~): giọng đi lên, như bị ngắt ở giữa."),
)

# Mỗi cặp: (nhóm, từ A, từ B). Hai từ chỉ khác nhau ở phần dễ nhầm.
PAIRS: tuple[tuple[str, Word, Word], ...] = (
    ("n-l", Word("lua-lua", "lửa", "🔥", "ngọn lửa"), Word("nua-nua", "nửa", "🌗", "một nửa")),
    ("n-l", Word("lo", "lo", "😟", "lo lắng"), Word("no", "no", "😋", "ăn no")),
    ("n-l", Word("lon", "lon", "🥫", "cái lon"), Word("non", "non", "🌱", "mầm non")),
    ("n-l", Word("lan", "lặn", "🤿", "lặn nước"), Word("nan", "nặn", "🏺", "nặn đất")),
    ("s-x", Word("suong", "sương", "🌫️", "giọt sương"), Word("xuong", "xương", "🦴", "khúc xương")),
    ("s-x", Word("sach", "sách", "📕", "quyển sách"), Word("xach", "xách", "👜", "xách túi")),
    ("s-x", Word("se", "sẻ", "🐦", "chim sẻ"), Word("xe", "xẻ", "🪚", "xẻ gỗ")),
    ("s-x", Word("sau", "sâu", "🐛", "con sâu"), Word("xau", "xâu", "🪡", "xâu kim")),
    ("tr-ch", Word("tre", "tre", "🎋", "cây tre"), Word("che", "che", "☂️", "che ô")),
    ("tr-ch", Word("tra", "trà", "🍵", "ấm trà"), Word("cha", "chà", "🧽", "chà rửa")),
    ("tr-ch", Word("trai", "trai", "🦪", "con trai"), Word("chai", "chai", "🍾", "cái chai")),
    ("hoi-nga", Word("nghi-hoi", "nghỉ", "😴", "nghỉ ngơi"), Word("nghi-nga", "nghĩ", "🤔", "suy nghĩ")),
    ("hoi-nga", Word("sua-nga", "sữa", "🥛", "cốc sữa"), Word("sua-hoi", "sửa", "🔧", "sửa chữa")),
    ("hoi-nga", Word("do-nga", "đỗ", "🫘", "hạt đỗ"), Word("do-hoi", "đổ", "🫗", "đổ nước")),
)

WORDS: dict[str, Word] = {word.key: word for _, a, b in PAIRS for word in (a, b)}


class ListenChooseError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def audio_object_key(word: Word) -> str:
    """Khóa audio gắn với nội dung từ: sửa chữ trong danh sách → tự tạo audio mới."""
    digest = hashlib.sha1(word.text.encode("utf-8")).hexdigest()[:10]
    return f"{_AUDIO_FOLDER}/{word.key}-{digest}.wav"


def _word_dict(word: Word) -> dict:
    return {"key": word.key, "text": word.text, "emoji": word.emoji, "meaning": word.meaning}


class ListenChooseService:
    def __init__(self, media=media_storage_service, tts_factory=TTSService):
        self.media = media
        self.tts_factory = tts_factory
        self._locks: dict[str, asyncio.Lock] = {}

    def game_data(self) -> dict:
        return {
            "groups": [{"key": g.key, "title": g.title, "hint": g.hint} for g in GROUPS],
            "pairs": [
                {"group": group, "words": [_word_dict(a), _word_dict(b)]} for group, a, b in PAIRS
            ],
        }

    async def audio_url(self, word_key: str) -> str:
        word = WORDS.get(word_key)
        if word is None:
            raise ListenChooseError(404, "WORD_NOT_FOUND", "Không tìm thấy từ trong trò chơi.")
        object_key = audio_object_key(word)
        # Một khóa cho mỗi từ: nhiều khách mở cùng lúc chỉ gọi TTS một lần.
        lock = self._locks.setdefault(word.key, asyncio.Lock())
        async with lock:
            try:
                if not self.media.object_exists(object_key):
                    await self._generate(word, object_key)
                return self.media.sign_url(object_key)
            except ListenChooseError:
                raise
            except Exception:
                logger.exception("Listen & choose audio failed for %s.", word.key)
                raise ListenChooseError(503, "AUDIO_UNAVAILABLE", "Chưa phát được âm thanh, bạn thử lại sau nhé.")

    async def _generate(self, word: Word, object_key: str) -> None:
        try:
            result = await self.tts_factory()._request_vocabulary_audio(word.text, ["normal"])
        except TTSServiceError as error:
            logger.warning("TTS unavailable for listen & choose: %s", error)
            raise ListenChooseError(503, "AUDIO_UNAVAILABLE", "Chưa phát được âm thanh, bạn thử lại sau nhé.")
        data = result.get("normal")
        if not isinstance(data, bytes) or not data:
            logger.warning("TTS failed for listen & choose word %s: %s", word.key, data)
            raise ListenChooseError(503, "AUDIO_UNAVAILABLE", "Chưa phát được âm thanh, bạn thử lại sau nhé.")
        self.media.put_bytes(object_key, data, _CONTENT_TYPE, {"source": "listen-choose", "word": word.key})


listen_choose_service = ListenChooseService()
