"""Test tích hợp Backend ↔ TTS Service (tạo 2 audio cho từ vựng).

TTS Service được giả lập bằng httpx.MockTransport trả về multipart giống hệt
endpoint /api/tts/generate-vocabulary; MinIO/DB dùng fake trong bộ nhớ.

Chạy: venv\\Scripts\\python -m unittest discover -s tests
"""
import io
import json
import unittest
import wave
from types import SimpleNamespace

import httpx

from app.models.vocabulary import Vocabulary
from app.service.media_storage_service import MediaStorageService
from app.service.tts_service import TTSService, parse_multipart, vocabulary_audio_fields


def wav_bytes(seconds=0.5):
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(22050)
        audio.writeframes(b"\x01\x00" * int(22050 * seconds))
    return output.getvalue()


class FakeTTSServer:
    """Giả lập TTS Service. fail = {"spelling", "normal"} để làm hỏng từng loại."""

    def __init__(self, fail=(), down=False, status_code=None):
        self.fail = set(fail)
        self.down = down
        self.status_code = status_code
        self.requests = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("Connection refused", request=request)
        body = json.loads(request.content)
        self.requests.append(body)
        if self.status_code:
            return httpx.Response(self.status_code, json={"error": "boom"})

        types = body.get("types") or ["spelling", "normal"]
        results = {}
        for audio_type in types:
            ok = audio_type not in self.fail
            results[audio_type] = {
                "success": ok,
                "filename": f"{audio_type}.wav" if ok else None,
                "error": None if ok else f"{audio_type} engine error",
            }
        if not any(item["success"] for item in results.values()):
            return httpx.Response(502, json={"success": False, "results": results})

        boundary = "testboundary123"
        chunks = [
            f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n'
            "Content-Type: application/json\r\n\r\n".encode(),
            json.dumps({"success": True, "spelling_text": "bờ, a, ba", "results": results}).encode(),
            b"\r\n",
        ]
        for audio_type, item in results.items():
            if item["success"]:
                chunks += [
                    f'--{boundary}\r\nContent-Disposition: form-data; name="{audio_type}"; '
                    f'filename="{audio_type}.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode(),
                    wav_bytes(),
                    b"\r\n",
                ]
        chunks.append(f"--{boundary}--\r\n".encode())
        return httpx.Response(
            200,
            content=b"".join(chunks),
            headers={"content-type": f"multipart/form-data; boundary={boundary}"},
        )


class FakeMedia:
    def __init__(self, fail_upload=False):
        self.objects = {}
        self.fail_upload = fail_upload
        self.uploads = 0

    async def upload_file(self, file, folder, media_type, object_name=None):
        self.uploads += 1
        if self.fail_upload:
            raise RuntimeError("MinIO unavailable")
        data = await file.read()
        MediaStorageService._validate_wav(data)  # cùng kiểm tra như MinIO thật
        key = f"{folder}/{object_name}.wav"
        self.objects[key] = data
        return {"object_key": key}

    def object_exists(self, key):
        return key in self.objects

    def get_file_url(self, key):
        return f"https://minio.test/{key}?signature=x"


class FakeVocabRepo:
    def __init__(self, vocabs):
        self.vocabs = {v.id: v for v in vocabs}
        self.saves = 0

    def save(self, _db, vocab):
        self.saves += 1
        return vocab

    def get(self, _db, vocab_id):
        return self.vocabs.get(vocab_id)

    def list_by_lesson_all(self, _db, lesson_id):
        return [v for v in self.vocabs.values() if v.lesson_id == lesson_id]


class FakeLessonRepo:
    def __init__(self, lesson):
        self.lesson = lesson

    def get_lesson(self, _db, _lesson_id):
        return self.lesson

    def save_lesson(self, _db, lesson):
        return lesson


class FakeDB:
    def rollback(self):
        pass


class NoopSpellingClips:
    """Kho âm đánh vần giả: test của TTSService không cần DB thật cho kho âm."""

    def __init__(self):
        self.calls = []

    async def ensure_for_words(self, _db, words, **_kwargs):
        self.calls.append(list(words))
        return {}


def make_vocab(vocab_id, word="bà", lesson_id=1):
    return Vocabulary(
        id=vocab_id,
        lesson_id=lesson_id,
        word=word,
        audio_status="pending",
        spelling_audio_status="pending",
        normal_audio_status="pending",
        approval_status="approved",
    )


class TTSServiceTests(unittest.IsolatedAsyncioTestCase):
    def build(self, vocabs, server=None, media=None, lesson=None):
        self.server = server or FakeTTSServer()
        self.media = media or FakeMedia()
        self.lesson = lesson or SimpleNamespace(approval_status="approved", is_active=False)
        self.repo = FakeVocabRepo(vocabs)
        TTSService._in_progress.clear()
        return TTSService(
            media=self.media,
            repo=self.repo,
            lesson_repo=FakeLessonRepo(self.lesson),
            base_url="http://tts.test",
            timeout=5,
            max_retries=2,
            retry_backoff=0,
            transport=httpx.MockTransport(self.server),
            spelling_clips=NoopSpellingClips(),
        )

    # 1
    async def test_both_audio_success(self):
        vocab = make_vocab(7)
        service = self.build([vocab])

        await service._generate_one(FakeDB(), vocab)

        self.assertEqual(vocab.spelling_audio_status, "ready")
        self.assertEqual(vocab.normal_audio_status, "ready")
        self.assertEqual(vocab.spelling_audio_object_key, "vocabularies/7/spelling.wav")
        self.assertEqual(vocab.normal_audio_object_key, "vocabularies/7/normal.wav")
        self.assertEqual(vocab.audio_status, "ready")
        self.assertEqual(vocab.audio_object_key, vocab.normal_audio_object_key)
        self.assertIsNone(vocab.audio_error)
        self.assertIsNotNone(vocab.audio_generated_at)
        self.assertEqual(self.server.requests[0]["types"], ["spelling", "normal"])
        self.assertEqual(self.server.requests[0]["text"], "bà")

        fields = vocabulary_audio_fields(vocab, self.media)
        self.assertIn("vocabularies/7/spelling.wav", fields["spelling_audio_url"])
        self.assertIn("vocabularies/7/normal.wav", fields["normal_audio_url"])
        self.assertEqual(fields["audio_url"], fields["normal_audio_url"])

    # 2
    async def test_spelling_failure_keeps_normal_audio(self):
        vocab = make_vocab(1)
        service = self.build([vocab], server=FakeTTSServer(fail={"spelling"}))

        await service._generate_one(FakeDB(), vocab)

        self.assertEqual(vocab.spelling_audio_status, "failed")
        self.assertIsNone(vocab.spelling_audio_object_key)
        self.assertEqual(vocab.normal_audio_status, "ready")
        self.assertEqual(vocab.audio_status, "failed")
        self.assertIn("spelling: spelling engine error", vocab.audio_error)

    # 3
    async def test_normal_failure_keeps_spelling_audio(self):
        vocab = make_vocab(1)
        service = self.build([vocab], server=FakeTTSServer(fail={"normal"}))

        await service._generate_one(FakeDB(), vocab)

        self.assertEqual(vocab.spelling_audio_status, "ready")
        self.assertEqual(vocab.normal_audio_status, "failed")
        self.assertIsNone(vocab.audio_object_key)
        self.assertIn("normal:", vocab.audio_error)

    # 4
    async def test_both_failures(self):
        vocab = make_vocab(1)
        service = self.build([vocab], server=FakeTTSServer(fail={"spelling", "normal"}))

        await service._generate_one(FakeDB(), vocab)

        self.assertEqual(vocab.spelling_audio_status, "failed")
        self.assertEqual(vocab.normal_audio_status, "failed")
        self.assertEqual(vocab.audio_status, "failed")
        self.assertIn("spelling engine error", vocab.audio_error)
        self.assertIn("normal engine error", vocab.audio_error)
        self.assertEqual(self.media.uploads, 0)

    # 5
    async def test_tts_service_unreachable_is_retried_then_marked_failed(self):
        vocab = make_vocab(1)
        server = FakeTTSServer(down=True)
        service = self.build([vocab], server=server)

        await service._generate_one(FakeDB(), vocab)  # không được ném lỗi

        self.assertEqual(vocab.audio_status, "failed")
        self.assertIn("Không thể kết nối TTS Service", vocab.audio_error)
        self.assertFalse(self.lesson.is_active)

    async def test_tts_5xx_retries_then_succeeds(self):
        vocab = make_vocab(1)
        server = FakeTTSServer(status_code=503)
        service = self.build([vocab], server=server)
        original = server.__call__
        calls = {"n": 0}

        def flaky(request):
            calls["n"] += 1
            server.status_code = 503 if calls["n"] == 1 else None
            return original(request)

        service.transport = httpx.MockTransport(flaky)
        await service._generate_one(FakeDB(), vocab)

        self.assertEqual(calls["n"], 2)
        self.assertEqual(vocab.audio_status, "ready")

    # 6
    async def test_minio_upload_failure(self):
        vocab = make_vocab(1)
        service = self.build([vocab], media=FakeMedia(fail_upload=True))

        await service._generate_one(FakeDB(), vocab)

        self.assertEqual(vocab.spelling_audio_status, "failed")
        self.assertEqual(vocab.normal_audio_status, "failed")
        self.assertIn("Upload MinIO thất bại", vocab.audio_error)
        self.assertIsNone(vocab.normal_audio_object_key)

    # 7
    async def test_lesson_with_many_vocabularies_is_activated(self):
        vocabs = [make_vocab(i, word=w) for i, w in enumerate(["bà", "quả táo", "con mèo"], start=1)]
        service = self.build(vocabs)

        summary = await service.generate_for_lesson(FakeDB(), 1)

        self.assertEqual(summary, {"total": 3, "ready": 3, "failed": 0})
        self.assertEqual(len(self.server.requests), 3)
        self.assertEqual(len(self.media.objects), 6)
        self.assertTrue(self.lesson.is_active)

    async def test_lesson_not_activated_when_one_audio_missing(self):
        vocabs = [make_vocab(1), make_vocab(2)]
        service = self.build(vocabs)
        await service._generate_one(FakeDB(), vocabs[0])
        self.server.fail = {"spelling"}

        await service.generate_for_lesson(FakeDB(), 1)

        self.assertFalse(self.lesson.is_active)

    # 8
    async def test_reapproving_lesson_does_not_regenerate_ready_audio(self):
        vocabs = [make_vocab(1), make_vocab(2)]
        service = self.build(vocabs)
        await service.generate_for_lesson(FakeDB(), 1)
        requests_after_first_run = len(self.server.requests)
        uploads_after_first_run = self.media.uploads

        await service.generate_for_lesson(FakeDB(), 1)

        self.assertEqual(len(self.server.requests), requests_after_first_run)
        self.assertEqual(self.media.uploads, uploads_after_first_run)

    async def test_ready_audio_missing_in_minio_is_regenerated(self):
        vocab = make_vocab(1)
        service = self.build([vocab])
        await service._generate_one(FakeDB(), vocab)
        del self.media.objects["vocabularies/1/normal.wav"]

        await service._generate_one(FakeDB(), vocab)

        self.assertEqual(self.server.requests[-1]["types"], ["normal"])
        self.assertIn("vocabularies/1/normal.wav", self.media.objects)

    async def test_concurrent_request_for_same_vocab_is_skipped(self):
        vocab = make_vocab(1)
        service = self.build([vocab])
        TTSService._in_progress.add(vocab.id)

        await service._generate_one(FakeDB(), vocab)

        self.assertEqual(self.server.requests, [])
        TTSService._in_progress.clear()

    # 9
    async def test_retry_only_the_failed_audio(self):
        vocab = make_vocab(1)
        service = self.build([vocab], server=FakeTTSServer(fail={"spelling"}))
        await service._generate_one(FakeDB(), vocab)
        normal_upload_count = self.media.uploads
        self.server.fail = set()

        await service.retry_failed(FakeDB(), vocab.id)

        self.assertEqual(self.server.requests[-1]["types"], ["spelling"])
        self.assertEqual(self.media.uploads, normal_upload_count + 1)
        self.assertEqual(vocab.audio_status, "ready")
        self.assertIsNone(vocab.audio_error)
        self.assertTrue(self.lesson.is_active)

    async def test_retry_specific_type_and_rejects_ready_audio(self):
        vocab = make_vocab(1)
        service = self.build([vocab], server=FakeTTSServer(fail={"normal"}))
        await service._generate_one(FakeDB(), vocab)

        with self.assertRaises(ValueError):
            await service.retry_failed(FakeDB(), vocab.id, "spelling")  # đã ready
        with self.assertRaises(ValueError):
            await service.retry_failed(FakeDB(), vocab.id, "slow")

        self.server.fail = set()
        await service.retry_failed(FakeDB(), vocab.id, "normal")
        self.assertEqual(self.server.requests[-1]["types"], ["normal"])
        self.assertEqual(vocab.normal_audio_status, "ready")



class RegenerateAudioTests(TTSServiceTests.__base__):
    """Tạo lại (ghi đè) audio đã có — sau khi đổi tốc độ / cách ngắt đánh vần ở TTS Service."""

    build = TTSServiceTests.build

    async def ready_vocab(self, server=None):
        vocab = make_vocab(5, word="cá")
        service = self.build([vocab], server=server)
        await service._generate_one(FakeDB(), vocab)
        self.assertEqual(vocab.audio_status, "ready")
        self.media.objects["vocabularies/5/spelling.wav"] = b"old"
        self.server.requests.clear()
        return vocab, service

    async def test_overwrites_ready_audio_at_same_key(self):
        vocab, service = await self.ready_vocab()
        error = await service.regenerate(FakeDB(), vocab, ["spelling"])
        self.assertIsNone(error)
        self.assertEqual(self.server.requests[0]["types"], ["spelling"])
        self.assertNotEqual(self.media.objects["vocabularies/5/spelling.wav"], b"old")
        self.assertEqual(vocab.spelling_audio_object_key, "vocabularies/5/spelling.wav")
        self.assertEqual((vocab.spelling_audio_status, vocab.audio_status), ("ready", "ready"))

    async def test_failure_keeps_old_audio_and_ready_status(self):
        vocab, service = await self.ready_vocab()
        service.transport = httpx.MockTransport(FakeTTSServer(fail={"spelling"}))
        error = await service.regenerate(FakeDB(), vocab, ["spelling"])
        self.assertIn("spelling engine error", error)
        self.assertEqual(self.media.objects["vocabularies/5/spelling.wav"], b"old")
        self.assertEqual((vocab.spelling_audio_status, vocab.audio_status), ("ready", "ready"))

        service.transport = httpx.MockTransport(FakeTTSServer(down=True))
        self.assertIn("TTS Service", await service.regenerate(FakeDB(), vocab, ["spelling"]))
        self.assertEqual(vocab.spelling_audio_status, "ready")

    async def test_script_runs_each_word_and_reports_failures(self):
        from app.scripts import regenerate_audio

        good, bad = make_vocab(1, word="bà"), make_vocab(2, word="cá")
        service = self.build([good, bad])

        async def regenerate(db, vocab, types):
            return "lỗi mạng" if vocab is bad else None

        service.regenerate = regenerate
        lines = []
        done, failed = await regenerate_audio.run(FakeDB(), [good, bad], ["spelling"],
                                                  service=service, delay=0, retries=1, out=lines.append)
        self.assertEqual((done, [v.id for v, _ in failed]), (1, [2]))
        self.assertTrue(lines[0].endswith("OK    #1 bà"))
        self.assertIn("LỖI  #2 cá: lỗi mạng", lines[1])


class ParseMultipartTests(unittest.TestCase):
    def test_binary_payload_with_crlf_is_preserved(self):
        payload = b"RIFF\r\n\r\n--not-boundary\r\n\x00\xff"
        body = (
            b'--b1\r\nContent-Disposition: form-data; name="normal"\r\n\r\n'
            + payload + b"\r\n--b1--\r\n"
        )
        self.assertEqual(parse_multipart(body, "multipart/form-data; boundary=b1")["normal"], payload)


if __name__ == "__main__":
    unittest.main()
