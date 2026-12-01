"""Test file đính kèm chat: kiểm tra định dạng, quyền, lỗi MinIO, link tải, REST multipart, realtime.

Chạy: venv\\Scripts\\python -m unittest tests.test_chat_attachments   (trong thư mục backend)
"""
import io
import re
import unittest
import wave
import zipfile
from unittest import mock

from PIL import Image
from sqlalchemy.exc import OperationalError

from app.models.message import Message
from app.models.message_attachment import MessageAttachment
from app.service.chat_attachment import MAX_ATTACHMENT_BYTES
from app.service.chat_policy import ChatError
from app.service.chat_service import chat_service
from tests.chat_fixtures import FakeStorage
from tests.test_chat_service import ChatServiceTestBase
from tests.test_chat_ws import ChatWsTestBase, expect

KEY_PATTERN = re.compile(r"^chat/(\d+)/(\d+)/[0-9a-f]{32}\.(\w+)$")


def png_bytes():
    output = io.BytesIO()
    Image.new("RGB", (8, 6), "orange").save(output, "PNG")
    return output.getvalue()


def jpeg_with_gps():
    exif = Image.Exif()
    exif[0x0110] = "KidPhone"  # Model
    exif[0x8825] = {2: (21.0, 1.0, 0.0)}  # GPSInfo
    output = io.BytesIO()
    Image.new("RGB", (8, 6), "green").save(output, "JPEG", exif=exif.tobytes())
    return output.getvalue()


def wav_bytes():
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 800)
    return output.getvalue()


def docx_bytes():
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
    return output.getvalue()


PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
MP3 = b"ID3" + b"\x00" * 64
WEBM = b"\x1a\x45\xdf\xa3" + b"\x00" * 64
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class AttachmentServiceTests(ChatServiceTestBase):
    def setUp(self):
        super().setUp()
        self.cid = self.open("admin", "expert")["id"]

    def upload(self, sender="admin", name="anh.png", mime="image/png", data=None, cid=None, **kwargs):
        return self.service.send_attachment_message(
            self.db, self.user(sender), cid or self.cid,
            filename=name, declared_type=mime, data=png_bytes() if data is None else data, **kwargs,
        )

    def test_supported_files_stored_with_server_generated_key(self):
        cases = [
            ("anh.png", "image/png", png_bytes(), "image"),
            ("ghi-am.webm", "audio/webm;codecs=opus", WEBM, "audio"),
            ("bai-hat.mp3", "audio/mpeg", MP3, "audio"),
            ("doc.wav", "audio/wav", wav_bytes(), "audio"),
            ("tai-lieu.pdf", "application/pdf", PDF, "file"),
            ("bai-tap.docx", DOCX_MIME, docx_bytes(), "file"),
            ("bai-tap.docx", "application/octet-stream", docx_bytes(), "file"),  # MIME chung của trình duyệt
        ]
        for name, mime, data, file_type in cases:
            with self.subTest(name=name, mime=mime):
                message, created = self.upload(name=name, mime=mime, data=data)
                self.assertTrue(created)
                self.assertEqual(message["message_type"], file_type)
                attachment = message["attachments"][0]
                self.assertEqual(attachment["file_name"], name)
                self.assertEqual(attachment["file_type"], file_type)
                self.assertTrue(attachment["url"].startswith("https://media.test/chat/"))
                key = self.db.query(MessageAttachment).filter(MessageAttachment.id == attachment["id"]).one().object_key
                cid, mid, ext = KEY_PATTERN.match(key).groups()
                self.assertEqual((int(cid), int(mid)), (self.cid, message["id"]))
                self.assertEqual("." + ext, name[name.rfind("."):])
                self.assertIn(key, self.storage.objects)

    def test_caption_and_last_message_preview(self):
        message, _ = self.upload(caption="  Ảnh bài tập\x00 hôm nay ")
        self.assertEqual(message["content"], "Ảnh bài tập hôm nay")
        conversation = self.service.get_conversation(self.db, self.user("expert"), self.cid)
        self.assertEqual(conversation["last_message"]["message_type"], "image")
        self.assertEqual(conversation["unread_count"], 1)

    def test_image_metadata_is_stripped(self):
        original = jpeg_with_gps()
        self.assertTrue(Image.open(io.BytesIO(original)).getexif())
        message, _ = self.upload(name="selfie.jpg", mime="image/jpeg", data=original)
        stored = next(iter(self.storage.objects.values()))["data"]
        self.assertFalse(Image.open(io.BytesIO(stored)).getexif())
        self.assertEqual(message["attachments"][0]["file_size"], len(stored))

    def test_rejected_files(self):
        cases = [
            ("virus.exe", "application/octet-stream", b"MZ\x90\x00", 415, "UNSUPPORTED_FILE_TYPE"),
            ("trang.html", "text/html", b"<script>alert(1)</script>", 415, "UNSUPPORTED_FILE_TYPE"),
            ("anh.svg", "image/svg+xml", b"<svg onload=alert(1)>", 415, "UNSUPPORTED_FILE_TYPE"),
            ("macro.docm", DOCX_MIME, docx_bytes(), 415, "UNSUPPORTED_FILE_TYPE"),
            ("khong-duoi", "image/png", png_bytes(), 415, "UNSUPPORTED_FILE_TYPE"),
            ("gia.png", "image/png", b"day khong phai anh", 400, "INVALID_FILE"),
            ("lech.png", "image/jpeg", png_bytes(), 400, "INVALID_FILE"),  # MIME không khớp
            ("doi-ten.pdf", "application/pdf", png_bytes(), 400, "INVALID_FILE"),
            ("rong.png", "image/png", b"", 400, "EMPTY_FILE"),
            ("to.png", "image/png", b"\x00" * (5 * 1024 * 1024 + 1), 413, "FILE_TOO_LARGE"),
        ]
        for name, mime, data, status, code in cases:
            with self.subTest(name=name):
                self.assertChatError(status, code, self.upload, name=name, mime=mime, data=data)
        self.assertEqual(self.storage.objects, {})
        self.assertEqual(self.db.query(Message).filter(Message.message_type != "text").count(), 0)

    def test_client_filename_never_used_as_object_key(self):
        message, _ = self.upload(name="../../etc/\x00passwd.png")
        self.assertEqual(message["attachments"][0]["file_name"], "passwd.png")
        (key,) = self.storage.objects
        self.assertRegex(key, KEY_PATTERN)

    def test_permission_checked_before_reading_file(self):
        self.assertChatError(404, "CONVERSATION_NOT_FOUND", self.upload, sender="student2", data=b"not even an image")
        self.assertEqual(self.storage.objects, {})

    def test_student_can_reply_with_file_in_admin_conversation(self):
        cid = self.open("admin", "student", "Gửi cô bài tập nhé")["id"]
        message, _ = self.upload(sender="student", cid=cid, name="bai.pdf", mime="application/pdf", data=PDF)
        self.assertEqual(message["sender_id"], self.ids["student"])

    def test_minio_failure_saves_nothing(self):
        self.storage.fail_put = True
        self.assertChatError(502, "UPLOAD_FAILED", self.upload)
        self.assertEqual(self.db.query(Message).count(), 0)  # tin nhắn bị rollback cùng file
        self.assertEqual(self.storage.objects, {})

    def test_database_failure_removes_uploaded_object(self):
        original_commit = self.db.commit

        def failing_commit():
            raise OperationalError("COMMIT", {}, Exception("db down"))

        with mock.patch.object(self.db, "commit", side_effect=failing_commit):
            with self.assertRaises(OperationalError):
                self.upload()
        self.db.commit = original_commit
        self.assertEqual(self.storage.objects, {})
        self.assertEqual(self.db.query(MessageAttachment).count(), 0)

    def test_resend_same_client_id_does_not_upload_twice(self):
        first, _ = self.upload(client_message_id="file-00001")
        again, created = self.upload(client_message_id="file-00001")
        self.assertFalse(created)
        self.assertEqual(first["id"], again["id"])
        self.assertEqual(len(self.storage.objects), 1)

    def test_attachment_url_access_rules(self):
        message, _ = self.upload(name="bai.pdf", mime="application/pdf", data=PDF)
        attachment_id = message["attachments"][0]["id"]
        link = self.service.get_attachment_url(self.db, self.user("expert"), attachment_id, download=True)
        self.assertIn("disposition=attachment", link["url"])
        self.assertEqual(link["file_name"], "bai.pdf")
        for outsider in ("student", "student2", "admin2"):
            with self.subTest(outsider=outsider):
                self.assertChatError(404, "ATTACHMENT_NOT_FOUND", self.service.get_attachment_url,
                                     self.db, self.user(outsider), attachment_id)
        self.assertChatError(404, "ATTACHMENT_NOT_FOUND", self.service.get_attachment_url,
                             self.db, self.user("admin"), 99999)
        # "Xóa ở phía tôi" → chính mình không lấy được link, người kia vẫn được.
        self.service.hide_message(self.db, self.user("expert"), message["id"])
        self.assertChatError(404, "ATTACHMENT_NOT_FOUND", self.service.get_attachment_url,
                             self.db, self.user("expert"), attachment_id)
        self.service.get_attachment_url(self.db, self.user("admin"), attachment_id)

    def test_recall_removes_attachment_access(self):
        message, _ = self.upload()
        attachment_id = message["attachments"][0]["id"]
        recalled, keys = self.service.recall_message(self.db, self.user("admin"), message["id"])
        self.assertEqual(recalled["attachments"], [])
        self.assertEqual(len(keys), 1)
        self.assertChatError(404, "ATTACHMENT_NOT_FOUND", self.service.get_attachment_url,
                             self.db, self.user("expert"), attachment_id)

    def test_missing_object_reports_not_found(self):
        message, _ = self.upload()
        self.storage.objects.clear()
        self.assertChatError(404, "ATTACHMENT_NOT_FOUND", self.service.get_attachment_url,
                             self.db, self.user("admin"), message["attachments"][0]["id"])


class AttachmentApiTests(ChatWsTestBase):
    def setUp(self):
        super().setUp()
        self.storage = FakeStorage()
        self._original_storage = chat_service.storage
        chat_service.storage = self.storage
        self.addCleanup(setattr, chat_service, "storage", self._original_storage)
        self.cid = self.open_conversation("admin", "expert")

    def post_file(self, user="admin", files=None, data=None, cid=None):
        files = files if files is not None else {"file": ("anh.png", png_bytes(), "image/png")}
        return self.rest(user).post(f"/api/chat/conversations/{cid or self.cid}/attachments", files=files, data=data)

    def test_upload_broadcasts_realtime_with_url(self):
        expert_ws = self.online("expert")
        response = self.post_file(data={"caption": "Xem ảnh nhé", "client_message_id": "upload-0001"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["code"], "201")
        event = expect(expert_ws, "message.new")
        message = event["data"]["message"]
        self.assertEqual(message["message_type"], "image")
        self.assertEqual(message["content"], "Xem ảnh nhé")
        self.assertTrue(message["attachments"][0]["url"])

    def test_form_validation(self):
        self.assertEqual(self.post_file(files={}, data={"caption": "x"}).json()["detail"]["code"], "FILE_REQUIRED")
        bad_id = self.post_file(data={"client_message_id": "bad id!"})
        self.assertEqual(bad_id.status_code, 422)
        extra = self.post_file(data={"sender_id": str(self.ids["expert"])})
        self.assertEqual(extra.status_code, 422)
        too_many = self.post_file(data={"a": "1", "b": "2", "c": "3", "d": "4"})
        self.assertEqual(too_many.status_code, 400)
        self.assertEqual(self.storage.objects, {})

    def test_oversized_request_rejected_before_reading(self):
        big = b"\x00" * (MAX_ATTACHMENT_BYTES + 128 * 1024)
        response = self.post_file(files={"file": ("to.webm", big, "audio/webm")})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()["detail"]["code"], "FILE_TOO_LARGE")

    def test_outsider_cannot_upload_or_fetch(self):
        self.assertEqual(self.post_file(user="student2").status_code, 404)
        attachment_id = self.post_file().json()["data"]["attachments"][0]["id"]
        self.assertEqual(self.rest("student2").get(f"/api/chat/attachments/{attachment_id}/url").status_code, 404)
        link = self.rest("expert").get(f"/api/chat/attachments/{attachment_id}/url?download=true")
        self.assertEqual(link.status_code, 200)
        self.assertIn("disposition=attachment", link.json()["data"]["url"])

    def test_rest_recall_deletes_object(self):
        message = self.post_file().json()["data"]
        self.assertEqual(len(self.storage.objects), 1)
        self.rest("admin").post(f"/api/chat/messages/{message['id']}/recall")
        self.assertEqual(self.storage.objects, {})


if __name__ == "__main__":
    unittest.main()
