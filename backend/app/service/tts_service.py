"""TTS Service — gọi Flask TTS server để tạo audio cho từ vựng.

Luồng:
  1. Gọi POST http://TTS_URL/generate → nhận WAV bytes
  2. Upload WAV lên MinIO qua MediaStorageService
  3. Cập nhật Vocabulary: audio_status, audio_object_key, audio_generated_at, tts_provider
  4. Sau mỗi từ, kiểm tra xem lesson có đủ điều kiện is_active chưa

Idempotency: bỏ qua từ đã có audio_status = "ready" (tránh tạo trùng khi Admin duyệt lại).
"""
import io
import logging
from datetime import datetime
from uuid import uuid4

import httpx
import starlette.datastructures
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.config.config import settings
from app.models.vocabulary import Vocabulary
from app.repository.lesson_repository import LessonRepository
from app.repository.vocabulary_repository import VocabularyRepository
from app.service.media_storage_service import MediaStorageError, media_storage_service

logger = logging.getLogger(__name__)

# TTS Flask server chạy trên cổng 5000 mặc định.
# AI_SERVICE_URL trong .env trỏ đến 8001 (AI riêng), TTS dùng port 5000.
# Nếu muốn cấu hình qua .env, thêm TTS_SERVICE_URL vào .env và settings.
_TTS_BASE_URL = "http://127.0.0.1:5000"
_TTS_TIMEOUT = 30.0  # giây — đủ cho gTTS gọi Google API
_TTS_PROVIDER = "gtts"


class TTSService:
    def __init__(
        self,
        media=media_storage_service,
        repo=VocabularyRepository,
        lesson_repo=LessonRepository,
    ):
        self.media = media
        self.repo = repo
        self.lesson_repo = lesson_repo

    # ── Folder helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _audio_folder(lesson_id: int) -> str:
        return f"vocabulary-audio/{lesson_id}"

    # ── Gọi Flask TTS server ──────────────────────────────────────────────────

    async def _fetch_audio_bytes(self, word: str) -> bytes:
        """Gọi POST /api/tts trên Flask TTS server, trả về WAV bytes."""
        payload = {"text": word, "speed": "normal", "spell": "normal"}
        try:
            async with httpx.AsyncClient(timeout=_TTS_TIMEOUT) as client:
                response = await client.post(
                    f"{_TTS_BASE_URL}/api/tts",
                    json=payload,
                )
            if response.status_code != 200:
                # Thử đọc JSON error message
                try:
                    detail = response.json().get("error", response.text[:200])
                except Exception:
                    detail = response.text[:200]
                raise RuntimeError(
                    f"TTS server trả về HTTP {response.status_code}: {detail}"
                )
            data = response.content
            if not data:
                raise RuntimeError("TTS server trả về dữ liệu rỗng.")
            return data
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                f"TTS server không phản hồi sau {_TTS_TIMEOUT}s."
            ) from exc
        except httpx.ConnectError as exc:
            raise RuntimeError(
                f"Không thể kết nối TTS server tại {_TTS_BASE_URL}. "
                "Hãy đảm bảo TTS server đang chạy (python app.py)."
            ) from exc

    # ── Upload audio lên MinIO ────────────────────────────────────────────────

    async def _upload_audio_bytes(self, data: bytes, folder: str, word: str) -> str:
        """Wrap bytes thành UploadFile rồi upload lên MinIO, trả về object_key."""
        filename = f"{uuid4().hex}.wav"
        upload = UploadFile(
            filename=filename,
            file=io.BytesIO(data),
            headers=starlette.datastructures.Headers(
                {"content-type": "audio/wav"}
            ),
        )
        result = await self.media.upload_file(upload, folder=folder, media_type="audio")
        return result["object_key"]

    # ── Xử lý một từ vựng ────────────────────────────────────────────────────

    async def _generate_one(self, db: Session, vocab: Vocabulary) -> None:
        """Tạo audio cho một Vocabulary.

        - Bỏ qua nếu audio đã sẵn sàng (idempotency).
        - Đặt generating → gọi TTS → upload MinIO → cập nhật DB.
        - Nếu lỗi bất kỳ bước nào: đặt failed + ghi error, KHÔNG throw.
        """
        # Idempotency: đã có audio tốt thì bỏ qua
        if vocab.audio_status == "ready" and vocab.audio_object_key:
            logger.debug(
                "Skipping vocab id=%s word=%r — audio already ready.", vocab.id, vocab.word
            )
            return

        # Đánh dấu đang xử lý
        vocab.audio_status = "generating"
        vocab.audio_error = None
        self.repo.save(db, vocab)

        object_key: str | None = None
        try:
            # 1. Lấy bytes WAV từ TTS server
            audio_bytes = await self._fetch_audio_bytes(vocab.word)

            # 2. Upload lên MinIO
            object_key = await self._upload_audio_bytes(
                audio_bytes,
                folder=self._audio_folder(vocab.lesson_id),
                word=vocab.word,
            )

            # 3. Cập nhật DB thành công
            vocab.audio_status = "ready"
            vocab.audio_object_key = object_key
            vocab.audio_error = None
            vocab.audio_generated_at = datetime.utcnow()
            vocab.tts_provider = _TTS_PROVIDER
            self.repo.save(db, vocab)
            logger.info(
                "Audio ready: vocab id=%s word=%r key=%s",
                vocab.id, vocab.word, object_key,
            )

        except Exception as exc:
            # Nếu upload MinIO thành công nhưng DB lỗi → vẫn ghi nhận
            # object_key để tránh file mồ côi, nhưng status là failed
            # và Admin có thể retry (lần retry sẽ ghi đè key mới).
            error_msg = str(exc)[:500]
            logger.exception(
                "Audio generation failed: vocab id=%s word=%r error=%s",
                vocab.id, vocab.word, error_msg,
            )
            vocab.audio_status = "failed"
            vocab.audio_error = error_msg
            # Nếu upload thành công nhưng DB chưa ghi → lưu key để cleanup sau
            if object_key:
                vocab.audio_object_key = object_key
            try:
                self.repo.save(db, vocab)
            except Exception:
                logger.exception(
                    "Cannot save failed status for vocab id=%s", vocab.id
                )

    # ── Tạo audio cho toàn bộ lesson ─────────────────────────────────────────

    async def generate_for_lesson(self, db: Session, lesson_id: int) -> None:
        """Tạo audio cho tất cả từ vựng trong lesson.

        - Chạy tuần tự; mỗi từ thất bại KHÔNG dừng các từ còn lại.
        - Sau khi xong, tự kiểm tra và cập nhật is_active cho lesson.
        """
        vocabs = self.repo.list_by_lesson_all(db, lesson_id)
        if not vocabs:
            logger.info("Lesson id=%s has no vocabularies — skipping TTS.", lesson_id)
            await self._maybe_activate_lesson(db, lesson_id)
            return

        for vocab in vocabs:
            await self._generate_one(db, vocab)

        await self._maybe_activate_lesson(db, lesson_id)

    # ── Retry audio thất bại ──────────────────────────────────────────────────

    async def retry_failed(self, db: Session, vocab_id: int) -> None:
        """Retry một từ vựng bị failed hoặc bị treo ở generating."""
        vocab = self.repo.get(db, vocab_id)
        if not vocab:
            raise ValueError(f"Vocabulary {vocab_id} not found.")
        # Cho phép retry cả "generating" bị treo lẫn "failed"
        if vocab.audio_status == "ready" and vocab.audio_object_key:
            raise ValueError(f"Vocabulary {vocab_id} đã có audio sẵn sàng.")
        await self._generate_one(db, vocab)
        await self._maybe_activate_lesson(db, vocab.lesson_id)

    # ── Kiểm tra và kích hoạt lesson ─────────────────────────────────────────

    async def _maybe_activate_lesson(self, db: Session, lesson_id: int) -> None:
        """Kích hoạt lesson nếu: đã approved + tất cả vocab có audio ready.

        Nếu lesson không có từ vựng → vẫn kích hoạt (bài học rỗng hợp lệ).
        """
        lesson = self.lesson_repo.get_lesson(db, lesson_id)
        if not lesson:
            return
        if lesson.approval_status != "approved":
            return  # Chưa được duyệt → không kích hoạt

        vocabs = self.repo.list_by_lesson_all(db, lesson_id)
        all_ready = all(
            v.audio_status == "ready" and v.audio_object_key
            for v in vocabs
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
