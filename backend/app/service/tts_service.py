"""TTS Service — gọi Text-to-Speech Service để tạo 2 audio cho từ vựng.

Mỗi từ vựng có 2 file độc lập:
  - spelling: đọc đánh vần, chậm, ngắt rõ (quy tắc đánh vần do TTS Service xử lý)
  - normal:   đọc nguyên từ, tự nhiên

Luồng cho một từ vựng:
  1. Xác định loại audio còn thiếu (bỏ qua loại đã ready + object còn trong MinIO)
  2. POST {TTS_SERVICE_URL}/api/tts/generate-vocabulary → multipart (metadata + file)
  3. Upload từng file lên MinIO: vocabularies/{vocabulary_id}/{spelling|normal}.wav
  4. Cập nhật trạng thái từng loại; trạng thái tổng hợp audio_status
  5. Kiểm tra lesson đủ điều kiện is_active

Một loại thất bại không ảnh hưởng loại còn lại; lỗi không bao giờ ném ra ngoài
_generate_one (trạng thái duyệt bài học không bị ảnh hưởng).
"""
import asyncio
import io
import json
import logging
import re
from datetime import datetime
from typing import Iterable

import httpx
import starlette.datastructures
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.config.config import settings
from app.models.vocabulary import Vocabulary
from app.repository.lesson_repository import LessonRepository
from app.repository.vocabulary_repository import VocabularyRepository
from app.service.media_storage_service import media_storage_service

logger = logging.getLogger(__name__)

AUDIO_TYPES = ("spelling", "normal")
_TTS_PROVIDER = "gtts"
_OUTPUT_FORMAT = "wav"
_CONTENT_TYPE = "audio/wav"
_GENERATE_PATH = "/api/tts/generate-vocabulary"


class TTSServiceError(RuntimeError):
    """TTS Service lỗi cho toàn bộ request (không kết nối được, timeout, 4xx/5xx...)."""


# ── Helpers cho trạng thái từng loại audio ────────────────────────────────────

def _status_attr(audio_type: str) -> str:
    return f"{audio_type}_audio_status"


def _key_attr(audio_type: str) -> str:
    return f"{audio_type}_audio_object_key"


def audio_object_key_for(vocabulary_id: int, audio_type: str) -> tuple[str, str]:
    """(folder, object_name) → key: vocabularies/{id}/{type}.wav"""
    return f"vocabularies/{vocabulary_id}", audio_type


def sync_aggregate_audio_status(vocab: Vocabulary) -> None:
    """audio_status tổng hợp: ready khi cả 2 ready; audio_object_key = file normal."""
    statuses = [getattr(vocab, _status_attr(t)) or "pending" for t in AUDIO_TYPES]
    keys = [getattr(vocab, _key_attr(t)) for t in AUDIO_TYPES]
    if all(s == "ready" for s in statuses) and all(keys):
        vocab.audio_status = "ready"
    elif "generating" in statuses:
        vocab.audio_status = "generating"
    elif "failed" in statuses:
        vocab.audio_status = "failed"
    else:
        vocab.audio_status = "pending"
    vocab.audio_object_key = vocab.normal_audio_object_key


def vocabulary_audio_fields(vocab: Vocabulary, media=media_storage_service) -> dict:
    """Các trường audio trả về Frontend. URL presigned được tạo tại thời điểm trả về,
    không lưu trong DB."""

    def url_for(status: str | None, key: str | None) -> str | None:
        if status != "ready" or not key:
            return None
        try:
            return media.get_file_url(key)
        except Exception:
            logger.exception("Could not generate audio URL for vocab id=%s key=%s", vocab.id, key)
            return None

    spelling_status = getattr(vocab, "spelling_audio_status", None) or "pending"
    normal_status = getattr(vocab, "normal_audio_status", None) or "pending"
    normal_url = url_for(normal_status, getattr(vocab, "normal_audio_object_key", None))
    return {
        "audio_status": vocab.audio_status,
        # audio_url (cũ) = file đọc thường, giữ tương thích cho màn hình hiện có
        "audio_url": normal_url,
        "audio_error": vocab.audio_error,
        "audio_generated_at": vocab.audio_generated_at,
        "tts_provider": getattr(vocab, "tts_provider", None),
        "spelling_audio_status": spelling_status,
        "spelling_audio_url": url_for(
            spelling_status, getattr(vocab, "spelling_audio_object_key", None)
        ),
        "normal_audio_status": normal_status,
        "normal_audio_url": normal_url,
    }


def reset_vocabulary_audio(vocab: Vocabulary) -> list[str]:
    """Đưa cả 2 audio về pending (vd: đổi chữ). Trả về các object key cũ cần xoá."""
    old_keys = {
        key
        for key in (
            vocab.audio_object_key,
            getattr(vocab, "spelling_audio_object_key", None),
            getattr(vocab, "normal_audio_object_key", None),
        )
        if key
    }
    for audio_type in AUDIO_TYPES:
        setattr(vocab, _status_attr(audio_type), "pending")
        setattr(vocab, _key_attr(audio_type), None)
    vocab.audio_status = "pending"
    vocab.audio_object_key = None
    vocab.audio_error = None
    vocab.audio_generated_at = None
    vocab.tts_provider = None
    return sorted(old_keys)


def parse_multipart(content: bytes, content_type: str) -> dict[str, bytes]:
    """Tách multipart/form-data thành {name: payload}. Boundary ngẫu nhiên nên
    split theo delimiter an toàn với dữ liệu nhị phân."""
    match = re.search(r'boundary="?([^";]+)"?', content_type or "")
    if not match:
        raise TTSServiceError("Response multipart thiếu boundary.")
    delimiter = b"--" + match.group(1).encode("ascii")
    parts: dict[str, bytes] = {}
    for raw in content.split(delimiter)[1:]:
        if raw.startswith(b"--"):
            break
        if raw.startswith(b"\r\n"):
            raw = raw[2:]
        if raw.endswith(b"\r\n"):
            raw = raw[:-2]
        head, sep, body = raw.partition(b"\r\n\r\n")
        if not sep:
            continue
        name = re.search(rb'name="([^"]+)"', head)
        if name:
            parts[name.group(1).decode("utf-8")] = body
    return parts


class TTSService:
    # Từ vựng đang được tạo audio trong process này → chống tạo trùng khi
    # Admin bấm duyệt/retry nhiều lần liên tiếp.
    _in_progress: set[int] = set()

    def __init__(
        self,
        media=media_storage_service,
        repo=VocabularyRepository,
        lesson_repo=LessonRepository,
        *,
        base_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        retry_backoff: float | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        spelling_clips=None,
    ):
        self.media = media
        self._spelling_clips = spelling_clips
        self.repo = repo
        self.lesson_repo = lesson_repo
        self.base_url = (base_url or settings.tts_service_url).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.tts_timeout_seconds
        self.max_retries = max_retries if max_retries is not None else settings.tts_max_retries
        self.retry_backoff = (
            retry_backoff if retry_backoff is not None else settings.tts_retry_backoff_seconds
        )
        self.transport = transport

    @property
    def spelling_clips(self):
        """Kho âm đánh vần dùng chung (app/service/spelling_clip_service.py)."""
        if self._spelling_clips is None:
            from app.service.spelling_clip_service import SpellingClipService

            self._spelling_clips = SpellingClipService(media=self.media, tts=self)
        return self._spelling_clips

    # ── Gọi TTS Service ───────────────────────────────────────────────────────

    async def _post_with_retry(self, payload: dict) -> httpx.Response:
        """POST có retry cho lỗi mạng / timeout / 5xx. 4xx không retry."""
        url = f"{self.base_url}{_GENERATE_PATH}"
        attempts = max(1, self.max_retries + 1)
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout, transport=self.transport
                ) as client:
                    response = await client.post(url, json=payload)
                if response.status_code < 500 or response.status_code == 502:
                    # 502 = TTS chạy nhưng cả 2 file thất bại → trả về để ghi lỗi chi tiết.
                    return response
                last_error = TTSServiceError(
                    f"TTS Service trả về HTTP {response.status_code}."
                )
            except httpx.TimeoutException as exc:
                last_error = TTSServiceError(
                    f"TTS Service không phản hồi sau {self.timeout}s."
                )
                last_error.__cause__ = exc
            except httpx.TransportError as exc:
                last_error = TTSServiceError(
                    f"Không thể kết nối TTS Service tại {self.base_url}. "
                    "Hãy đảm bảo TTS Service đang chạy (cd text-to-speech && python app.py)."
                )
                last_error.__cause__ = exc
            if attempt < attempts:
                logger.warning(
                    "TTS request failed (attempt %s/%s): %s", attempt, attempts, last_error
                )
                await asyncio.sleep(self.retry_backoff * attempt)
        raise last_error  # type: ignore[misc]

    async def _request_vocabulary_audio(
        self, word: str, audio_types: list[str], spelling_text: str | None = None
    ) -> dict[str, bytes | str]:
        """Gọi TTS Service. Trả về {audio_type: bytes (thành công) | str (thông báo lỗi)}.

        Nội dung đánh vần (spelling_text) mặc định do TTS Service tạo theo quy tắc của
        ngôn ngữ — nơi đã có sẵn bộ đánh vần tiếng Việt. Truyền spelling_text để đọc
        nguyên văn bằng giọng đánh vần (dùng cho kho âm: "trờ", "ương", "huyền").
        """
        payload = {
            "text": word,
            "language": settings.tts_language,
            "voice": settings.tts_voice,
            "output_format": _OUTPUT_FORMAT,
            "types": audio_types,
        }
        if spelling_text:
            payload["spelling_text"] = spelling_text
        response = await self._post_with_retry(payload)

        if response.status_code == 502:
            body = response.json()
            return {
                t: (body.get("results", {}).get(t, {}).get("error") or "TTS tạo audio thất bại.")
                for t in audio_types
            }
        if response.status_code != 200:
            try:
                detail = response.json().get("error", response.text[:200])
            except Exception:
                detail = response.text[:200]
            raise TTSServiceError(f"TTS Service trả về HTTP {response.status_code}: {detail}")

        parts = parse_multipart(response.content, response.headers.get("content-type", ""))
        if "metadata" not in parts:
            raise TTSServiceError("Response TTS thiếu phần metadata.")
        metadata = json.loads(parts["metadata"].decode("utf-8"))
        logger.debug("TTS spelling_text for %r: %s", word, metadata.get("spelling_text"))

        results: dict[str, bytes | str] = {}
        for audio_type in audio_types:
            info = metadata.get("results", {}).get(audio_type) or {}
            data = parts.get(audio_type)
            if info.get("success") and data:
                results[audio_type] = data
            else:
                results[audio_type] = info.get("error") or "TTS không trả về file audio."
        return results

    # ── Upload audio lên MinIO ────────────────────────────────────────────────

    async def request_clip_audio(self, text: str) -> bytes:
        """Một mảnh của kho âm đánh vần, đọc nguyên văn bằng giọng đánh vần (chậm, ngắt rõ)
        để khớp với audio "Đọc đánh vần" của từ. Lỗi → TTSServiceError."""
        outcome = (await self._request_vocabulary_audio(text, ["spelling"], spelling_text=text)).get("spelling")
        if isinstance(outcome, bytes):
            return outcome
        raise TTSServiceError(outcome or "TTS không trả về file audio.")

    async def upload_wav(self, folder: str, object_name: str, data: bytes) -> str:
        """Upload WAV lên MinIO với key cố định {folder}/{object_name}.wav, trả về object_key."""
        upload = UploadFile(
            filename=f"{object_name}.{_OUTPUT_FORMAT}",
            file=io.BytesIO(data),
            headers=starlette.datastructures.Headers({"content-type": _CONTENT_TYPE}),
        )
        result = await self.media.upload_file(
            upload, folder=folder, media_type="audio", object_name=object_name
        )
        return result["object_key"]

    async def _upload_audio(self, vocab_id: int, audio_type: str, data: bytes) -> str:
        """Upload WAV lên MinIO với key cố định, trả về object_key."""
        folder, object_name = audio_object_key_for(vocab_id, audio_type)
        return await self.upload_wav(folder, object_name, data)

    # ── Xác định audio cần tạo ────────────────────────────────────────────────

    def _is_ready(self, vocab: Vocabulary, audio_type: str) -> bool:
        """ready + object key còn tồn tại trong MinIO."""
        key = getattr(vocab, _key_attr(audio_type))
        if getattr(vocab, _status_attr(audio_type)) != "ready" or not key:
            return False
        try:
            return self.media.object_exists(key)
        except Exception:
            # Không kiểm tra được (MinIO tạm lỗi) → coi như còn, tránh tạo lại vô ích.
            logger.warning("Cannot verify audio object %s; assuming it exists.", key)
            return True

    def missing_audio_types(self, vocab: Vocabulary) -> list[str]:
        return [t for t in AUDIO_TYPES if not self._is_ready(vocab, t)]

    # ── Xử lý một từ vựng ────────────────────────────────────────────────────

    async def _generate_one(
        self,
        db: Session,
        vocab: Vocabulary,
        audio_types: Iterable[str] | None = None,
    ) -> None:
        """Tạo các audio còn thiếu (hoặc audio_types chỉ định) cho một từ vựng.

        Không bao giờ ném lỗi: lỗi được ghi vào trạng thái từng loại audio.
        """
        if vocab.id in self._in_progress:
            logger.info("Vocab id=%s is already generating audio — skipped.", vocab.id)
            return

        missing = self.missing_audio_types(vocab)
        targets = [t for t in AUDIO_TYPES if t in (audio_types or missing) and t in missing]
        if not targets:
            before = (vocab.audio_status, vocab.audio_object_key)
            sync_aggregate_audio_status(vocab)
            if before != (vocab.audio_status, vocab.audio_object_key):
                self.repo.save(db, vocab)
            logger.debug("Vocab id=%s audio already ready — skipped.", vocab.id)
            return

        self._in_progress.add(vocab.id)
        try:
            for audio_type in targets:
                setattr(vocab, _status_attr(audio_type), "generating")
            vocab.audio_error = None
            sync_aggregate_audio_status(vocab)
            self.repo.save(db, vocab)

            try:
                results = await self._request_vocabulary_audio(vocab.word, targets)
            except Exception as exc:
                logger.exception("TTS request failed for vocab id=%s", vocab.id)
                results = {t: str(exc)[:300] or type(exc).__name__ for t in targets}

            errors: list[str] = []
            for audio_type in targets:
                outcome = results.get(audio_type)
                if isinstance(outcome, bytes):
                    try:
                        key = await self._upload_audio(vocab.id, audio_type, outcome)
                    except Exception as exc:
                        logger.exception(
                            "Upload %s audio failed for vocab id=%s", audio_type, vocab.id
                        )
                        outcome = f"Upload MinIO thất bại: {exc}"
                    else:
                        setattr(vocab, _key_attr(audio_type), key)
                        setattr(vocab, _status_attr(audio_type), "ready")
                        continue
                setattr(vocab, _status_attr(audio_type), "failed")
                errors.append(f"{audio_type}: {outcome or 'không rõ lỗi'}")

            if any(getattr(vocab, _status_attr(t)) == "ready" for t in targets):
                vocab.audio_generated_at = datetime.utcnow()
                vocab.tts_provider = _TTS_PROVIDER
            vocab.audio_error = "; ".join(errors)[:1000] or None
            sync_aggregate_audio_status(vocab)
            self.repo.save(db, vocab)
            logger.info(
                "Vocab id=%s word=%r audio: spelling=%s normal=%s",
                vocab.id, vocab.word, vocab.spelling_audio_status, vocab.normal_audio_status,
            )
        except Exception:
            # Lỗi ngoài dự kiến (vd: DB) — cố gắng không để trạng thái kẹt ở "generating".
            logger.exception("Audio generation crashed for vocab id=%s", vocab.id)
            try:
                db.rollback()
                for audio_type in targets:
                    if getattr(vocab, _status_attr(audio_type)) == "generating":
                        setattr(vocab, _status_attr(audio_type), "failed")
                vocab.audio_error = "Lỗi hệ thống khi lưu audio."
                sync_aggregate_audio_status(vocab)
                self.repo.save(db, vocab)
            except Exception:
                logger.exception("Cannot save failed status for vocab id=%s", vocab.id)
        finally:
            self._in_progress.discard(vocab.id)

    # ── Tạo audio cho toàn bộ lesson ─────────────────────────────────────────

    async def generate_for_lesson(self, db: Session, lesson_id: int) -> dict:
        """Tạo audio còn thiếu cho tất cả từ vựng trong lesson.

        Chạy tuần tự từng từ (2 file của một từ được TTS tạo song song);
        từ thất bại KHÔNG dừng các từ còn lại. Trả về thống kê.
        """
        vocabs = self.repo.list_by_lesson_all(db, lesson_id)
        for vocab in vocabs:
            await self._generate_one(db, vocab)
        await self._maybe_activate_lesson(db, lesson_id)
        # Audio từng mảnh đánh vần (âm đầu, vần, thanh, cả tiếng) cho khối ghép tiếng;
        # mảnh đã có trong kho được dùng lại. Lỗi không ảnh hưởng audio của từ.
        await self.spelling_clips.ensure_for_words(db, [v.word for v in vocabs])

        summary = {
            "total": len(vocabs),
            "ready": sum(1 for v in vocabs if v.audio_status == "ready"),
            "failed": sum(1 for v in vocabs if v.audio_status == "failed"),
        }
        logger.info("Lesson id=%s TTS summary: %s", lesson_id, summary)
        self._notify_failed_audio(db, lesson_id, [v.word for v in vocabs if v.audio_status == "failed"])
        return summary

    def _notify_failed_audio(self, db: Session, lesson_id: int, failed_words: list[str]) -> None:
        """Báo cho giảng viên tạo bài khi còn từ chưa tạo được audio; lỗi ghi thông báo chỉ log."""
        if not failed_words:
            return
        from app.service import expert_notification_service as expert_notify

        try:
            lesson = self.lesson_repo.get_lesson(db, lesson_id)
            if lesson is None:
                return
            if expert_notify.audio_failed(db, lesson, failed_words):
                db.commit()
        except Exception:
            db.rollback()
            logger.exception("Could not save the audio-failed notification for lesson id=%s", lesson_id)

    # ── Retry audio ───────────────────────────────────────────────────────────

    async def retry_failed(
        self, db: Session, vocab_id: int, audio_type: str | None = None
    ) -> None:
        """Tạo lại audio chưa ready của một từ; audio_type để retry riêng 1 file."""
        vocab = self.repo.get(db, vocab_id)
        if not vocab:
            raise ValueError(f"Vocabulary {vocab_id} not found.")
        if audio_type is not None and audio_type not in AUDIO_TYPES:
            raise ValueError(f"Loại audio không hợp lệ: {audio_type}")
        missing = self.missing_audio_types(vocab)
        if not missing or (audio_type and audio_type not in missing):
            raise ValueError(f"Vocabulary {vocab_id} đã có audio sẵn sàng.")
        await self._generate_one(db, vocab, [audio_type] if audio_type else None)
        await self._maybe_activate_lesson(db, vocab.lesson_id)
        # Bù luôn các mảnh đánh vần còn thiếu / lỗi của từ này (mảnh đã có được bỏ qua).
        await self.spelling_clips.ensure_for_words(db, [vocab.word])

    # ── Tạo lại audio đã có (đổi giọng / tốc độ đánh vần) ────────────────────

    async def regenerate(self, db: Session, vocab: Vocabulary, audio_types: Iterable[str]) -> str | None:
        """Tạo lại và GHI ĐÈ audio của một từ (kể cả khi đang ready), giữ nguyên object key.

        Dùng khi đổi cách đọc ở TTS Service (vd. tốc độ / cách ngắt khi đánh vần). Lỗi KHÔNG làm hỏng
        trạng thái hiện có: file cũ vẫn được giữ, chỉ trả về thông báo lỗi. Trả None nếu thành công.
        """
        targets = [t for t in AUDIO_TYPES if t in audio_types]
        if not targets:
            return "Không có loại audio cần tạo lại."
        if vocab.id in self._in_progress:
            return "Từ này đang được tạo audio."
        self._in_progress.add(vocab.id)
        try:
            try:
                results = await self._request_vocabulary_audio(vocab.word, targets)
            except Exception as exc:
                return str(exc)[:300] or type(exc).__name__
            errors = []
            for audio_type in targets:
                outcome = results.get(audio_type)
                if not isinstance(outcome, bytes):
                    errors.append(f"{audio_type}: {outcome or 'không rõ lỗi'}")
                    continue
                try:
                    key = await self._upload_audio(vocab.id, audio_type, outcome)
                except Exception as exc:
                    errors.append(f"{audio_type}: Upload MinIO thất bại: {exc}")
                    continue
                setattr(vocab, _key_attr(audio_type), key)
                setattr(vocab, _status_attr(audio_type), "ready")
            if len(errors) < len(targets):
                vocab.audio_generated_at = datetime.utcnow()
                vocab.tts_provider = _TTS_PROVIDER
                if not errors:
                    vocab.audio_error = None
                sync_aggregate_audio_status(vocab)
                self.repo.save(db, vocab)
            return "; ".join(errors) or None
        finally:
            self._in_progress.discard(vocab.id)

    # ── Kiểm tra và kích hoạt lesson ─────────────────────────────────────────

    async def _maybe_activate_lesson(self, db: Session, lesson_id: int) -> None:
        """Kích hoạt lesson nếu: đã approved + tất cả vocab có đủ 2 audio ready.

        Nếu lesson không có từ vựng → vẫn kích hoạt (bài học rỗng hợp lệ).
        """
        lesson = self.lesson_repo.get_lesson(db, lesson_id)
        if not lesson:
            return
        if lesson.approval_status != "approved":
            return  # Chưa được duyệt → không kích hoạt

        vocabs = self.repo.list_by_lesson_all(db, lesson_id)
        all_ready = all(
            getattr(v, _status_attr(t)) == "ready" and getattr(v, _key_attr(t))
            for v in vocabs
            for t in AUDIO_TYPES
        )

        if all_ready and not lesson.is_active:
            lesson.is_active = True
            self.lesson_repo.save_lesson(db, lesson)
            logger.info(
                "Lesson id=%s activated — all %d vocabulary audio ready.",
                lesson_id, len(vocabs),
            )
        elif not all_ready and lesson.is_active:
            # Trường hợp có từ vựng mới được thêm sau khi lesson đã active
            lesson.is_active = False
            self.lesson_repo.save_lesson(db, lesson)
            logger.info(
                "Lesson id=%s deactivated — not all vocabulary audio ready.",
                lesson_id,
            )


tts_service = TTSService()
