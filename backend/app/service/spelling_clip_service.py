"""Kho âm đánh vần dùng chung (bảng spelling_clips).

Mỗi tiếng được tách thành các mảnh mà bé có thể bấm nghe trên trang học:
    trường → âm đầu "trờ" + vần "ương" + thanh "huyền" + cả tiếng "trường"
Mảnh là tập hữu hạn và lặp lại giữa các từ ("trờ" có trong trường, tre, trâu…), nên mỗi
chữ chỉ tạo audio MỘT lần rồi mọi từ dùng lại. Audio đọc bằng giọng đánh vần của TTS
Service, giống audio "Đọc đánh vần" của từ.

  - ensure_for_words(): tạo audio cho các mảnh còn thiếu (gọi sau khi tạo audio bài học,
    hoặc từ script app.scripts.generate_spelling_clips). Không bao giờ ném lỗi.
  - attach_urls(): gắn URL audio từng mảnh vào danh sách tiếng trả về Frontend.
"""
import asyncio
import logging
import unicodedata
from typing import Iterable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.spelling_clip import SpellingClip
from app.service.media_storage_service import media_storage_service
from app.utils.vietnamese_syllable import analyze_word

logger = logging.getLogger(__name__)

CLIP_FOLDER = "spelling-clips"
CLIP_PARTS = ("initial", "rhyme", "tone", "syllable")
MAX_CLIP_TEXT = 50


def _normalize(text: str | None) -> str:
    return unicodedata.normalize("NFC", text or "").strip().lower()


def syllable_clip_texts(syllable: dict) -> dict[str, str]:
    """{mảnh: chữ cần đọc} của một tiếng (dict của analyze_syllable).

    Tiếng không đúng cấu trúc tiếng Việt chỉ có mảnh "syllable" (bé nghe cả tiếng)."""
    texts = {"syllable": syllable.get("text")}
    if syllable.get("valid"):
        texts["initial"] = syllable.get("initial_name")
        texts["rhyme"] = syllable.get("rhyme_spoken") or syllable.get("rhyme")
        texts["tone"] = syllable.get("tone_name")
    cleaned = {part: _normalize(text) for part, text in texts.items()}
    return {part: text for part, text in cleaned.items() if text and len(text) <= MAX_CLIP_TEXT}


def collect_clip_texts(words: Iterable[str]) -> dict[str, str]:
    """{chữ: loại} của mọi mảnh trong các từ; loại = lần gặp đầu tiên."""
    found: dict[str, str] = {}
    for word in words:
        for syllable in analyze_word(word or ""):
            for part, text in syllable_clip_texts(syllable).items():
                found.setdefault(text, part)
    return found


class SpellingClipService:
    # Mảnh đang được tạo trong process này → hai bài duyệt cùng lúc không tạo trùng.
    _in_progress: set[str] = set()

    def __init__(self, media=media_storage_service, tts=None, *, delay: float = 0.5):
        self.media = media
        self._tts = tts
        self.delay = delay  # nghỉ giữa các lần gọi TTS (Google TTS dễ báo 429 khi gọi dồn)

    @property
    def tts(self):
        if self._tts is None:
            from app.service.tts_service import TTSService

            self._tts = TTSService(media=self.media)
        return self._tts

    # ── Đọc kho ───────────────────────────────────────────────────────────────

    def _clips_by_text(self, db: Session, texts: Iterable[str]) -> dict[str, SpellingClip]:
        texts = sorted(set(texts))
        if not texts:
            return {}
        rows = db.query(SpellingClip).filter(SpellingClip.text.in_(texts)).all()
        return {row.text: row for row in rows}

    def _url(self, key: str) -> str | None:
        # Mảnh "ready" chắc chắn có file → ký URL cục bộ, không hỏi MinIO từng file.
        try:
            sign = getattr(self.media, "sign_url", None)
            return sign(key) if sign else self.media.get_file_url(key)
        except Exception:
            logger.exception("Could not sign spelling clip URL key=%s", key)
            return None

    def attach_urls(self, db: Session, syllable_lists: Iterable[list[dict]]) -> None:
        """Gắn {initial,rhyme,tone,syllable}_audio_url vào từng tiếng (sửa tại chỗ).
        Mảnh chưa có audio → None; Frontend khi đó dùng giọng đọc của thiết bị."""
        syllable_lists = list(syllable_lists)
        wanted = {
            text
            for syllables in syllable_lists
            for syllable in syllables
            for text in syllable_clip_texts(syllable).values()
        }
        try:
            clips = self._clips_by_text(db, wanted)
        except Exception:
            logger.exception("Could not load spelling clips")
            clips = {}
        urls = {
            text: self._url(clip.object_key)
            for text, clip in clips.items()
            if clip.status == "ready" and clip.object_key
        }
        for syllables in syllable_lists:
            for syllable in syllables:
                texts = syllable_clip_texts(syllable)
                for part in CLIP_PARTS:
                    syllable[f"{part}_audio_url"] = urls.get(texts.get(part))

    # ── Tạo audio còn thiếu ──────────────────────────────────────────────────

    def _ensure_rows(self, db: Session, texts: dict[str, str]) -> dict[str, SpellingClip]:
        rows = self._clips_by_text(db, texts)
        missing = [text for text in texts if text not in rows]
        if missing:
            db.add_all(SpellingClip(text=text, kind=texts[text], status="pending") for text in missing)
            try:
                db.commit()
            except IntegrityError:
                # Một tiến trình khác vừa thêm cùng chữ → đọc lại là đủ.
                db.rollback()
            rows = self._clips_by_text(db, texts)
        return rows

    def _needs_audio(self, clip: SpellingClip, regenerate: bool) -> bool:
        if clip.source == "recorded":
            return False  # ghi âm của chuyên gia không bao giờ bị TTS ghi đè
        if regenerate or clip.status != "ready" or not clip.object_key:
            return True
        try:
            return not self.media.object_exists(clip.object_key)
        except Exception:
            return False  # không kiểm tra được MinIO → coi như còn, tránh tạo lại vô ích

    async def _generate(self, db: Session, clip: SpellingClip) -> bool:
        clip.status = "generating"
        clip.error = None
        db.commit()
        try:
            data = await self.tts.request_clip_audio(clip.text)
            clip.object_key = await self.tts.upload_wav(CLIP_FOLDER, str(clip.id), data)
            clip.status = "ready"
        except Exception as exc:
            logger.warning("Spelling clip %r failed: %s", clip.text, exc)
            clip.status = "failed"
            clip.error = (str(exc) or type(exc).__name__)[:1000]
        db.commit()
        return clip.status == "ready"

    async def ensure_for_words(self, db: Session, words: Iterable[str], *, regenerate: bool = False) -> dict:
        """Tạo audio cho mọi mảnh còn thiếu của các từ. Trả về thống kê; không ném lỗi."""
        summary = {"total": 0, "created": 0, "failed": 0, "skipped": 0}
        try:
            texts = collect_clip_texts(words)
            summary["total"] = len(texts)
            rows = self._ensure_rows(db, texts)
            todo = [
                rows[text] for text in texts
                if text in rows and text not in self._in_progress and self._needs_audio(rows[text], regenerate)
            ]
            summary["skipped"] = summary["total"] - len(todo)
            for index, clip in enumerate(todo):
                if index and self.delay:
                    await asyncio.sleep(self.delay)
                self._in_progress.add(clip.text)
                try:
                    ok = await self._generate(db, clip)
                finally:
                    self._in_progress.discard(clip.text)
                summary["created" if ok else "failed"] += 1
        except Exception:
            logger.exception("Spelling clip generation crashed")
            try:
                db.rollback()
            except Exception:
                pass
        logger.info("Spelling clips: %s", summary)
        return summary


spelling_clip_service = SpellingClipService()
