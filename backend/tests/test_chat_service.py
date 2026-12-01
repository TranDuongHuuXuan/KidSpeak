"""Test nghiệp vụ ChatService trên SQLite in-memory.

Chạy: venv\\Scripts\\python -m unittest tests.test_chat_service   (trong thư mục backend)
"""
import unittest
from datetime import timedelta

from app.core.roles import STUDENT_ROLE_ID
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.message_attachment import MessageAttachment
from app.models.user import User
from app.repository.chat_repository import ChatRepository
from app.service.chat_policy import ChatError
from app.service.chat_service import ChatService, utcnow
from tests.chat_fixtures import FakeStorage, load_user, make_session_factory, seed_users


class ChatServiceTestBase(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        self.db = self.Session()
        self.ids = seed_users(self.db)
        self.storage = FakeStorage()
        self.service = ChatService(
            repository=ChatRepository(),
            avatar_resolver=lambda _id, _avatar: None,
            storage=self.storage,
        )

    def tearDown(self):
        self.db.close()
        self.Session.kw["bind"].dispose()

    def user(self, key):
        return load_user(self.db, self.ids[key])

    def open(self, initiator, recipient, message=None):
        return self.service.create_conversation(
            self.db, self.user(initiator), self.ids[recipient], initial_message=message
        )["conversation"]

    def send(self, sender, conversation_id, content="Xin chào", **kwargs):
        return self.service.send_text_message(self.db, self.user(sender), conversation_id, content, **kwargs)

    def assertChatError(self, status, code, fn, *args, **kwargs):
        with self.assertRaises(ChatError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual((ctx.exception.status_code, ctx.exception.code), (status, code))


class PermissionTests(ChatServiceTestBase):
    """9 kịch bản phân quyền bắt buộc."""

    def test_1_admin_creates_conversation_with_expert(self):
        conversation = self.open("admin", "expert", "Chào chuyên gia")
        self.assertEqual(conversation["conversation_type"], "ADMIN_EXPERT")
        self.assertEqual(conversation["last_message"]["content"], "Chào chuyên gia")

    def test_2_admin_creates_conversation_with_student(self):
        conversation = self.open("admin", "student", "Chào con")
        self.assertEqual(conversation["conversation_type"], "ADMIN_STUDENT")
        self.assertEqual(conversation["created_by"], self.ids["admin"])

    def test_3_expert_creates_conversation_with_admin(self):
        self.assertEqual(self.open("expert2", "admin")["conversation_type"], "ADMIN_EXPERT")

    def test_4_expert_creates_conversation_with_linked_student(self):
        self.assertEqual(self.open("expert", "student")["conversation_type"], "EXPERT_STUDENT")

    def test_4b_expert_cannot_create_conversation_with_unlinked_student(self):
        self.assertChatError(403, "STUDENT_NOT_ASSIGNED", self.open, "expert2", "student")

    def test_5_student_creates_conversation_with_any_expert(self):
        self.assertEqual(self.open("student", "expert2")["conversation_type"], "EXPERT_STUDENT")

    def test_6_student_cannot_create_conversation_with_admin(self):
        self.assertChatError(403, "STUDENT_CANNOT_INITIATE_ADMIN", self.open, "student", "admin", "Chào admin")
        self.assertEqual(self.db.query(Conversation).count(), 0)

    def test_7_student_replies_in_admin_created_conversation(self):
        conversation = self.open("admin", "student", "Chào con")
        message, created = self.send("student", conversation["id"], "Dạ con chào thầy")
        self.assertTrue(created)
        self.assertEqual(message["sender_id"], self.ids["student"])
        # Mở lại bằng recipient_id chỉ trả hội thoại có sẵn, không tạo mới.
        again = self.service.create_conversation(self.db, self.user("student"), self.ids["admin"])
        self.assertFalse(again["created"])
        self.assertTrue(again["conversation"]["permission"]["can_send"])

    def test_8_student_cannot_message_admin_without_conversation(self):
        # Không có hội thoại → không thể gửi; tạo cũng bị chặn.
        self.assertChatError(403, "STUDENT_CANNOT_INITIATE_ADMIN", self.open, "student", "admin2")
        # Kể cả khi hội thoại ADMIN_STUDENT bị chèn với created_by sai (không phải admin).
        conversation = self.open("admin", "student")
        self.db.query(Conversation).filter(Conversation.id == conversation["id"]).update(
            {Conversation.created_by: self.ids["student"]}
        )
        self.db.commit()
        self.assertChatError(403, "STUDENT_CANNOT_INITIATE_ADMIN", self.send, "student", conversation["id"])

    def test_9_user_cannot_access_foreign_conversation(self):
        conversation = self.open("admin", "expert", "Bí mật")
        cid = conversation["id"]
        outsider = self.user("student2")
        for call in (
            lambda: self.service.get_conversation(self.db, outsider, cid),
            lambda: self.service.list_messages(self.db, outsider, cid, None, None, 30),
            lambda: self.service.send_text_message(self.db, outsider, cid, "chen ngang"),
            lambda: self.service.mark_read(self.db, outsider, cid),
            lambda: self.service.search_messages(self.db, outsider, cid, "Bí", 10),
            lambda: self.service.hide_message(self.db, outsider, conversation["last_message"]["id"]),
            lambda: self.service.recall_message(self.db, outsider, conversation["last_message"]["id"]),
        ):
            with self.subTest(call=call):
                self.assertChatError(404, "CONVERSATION_NOT_FOUND", call)
        self.assertChatError(404, "CONVERSATION_NOT_FOUND", self.service.get_conversation, self.db, outsider, 9999)


class ConversationRuleTests(ChatServiceTestBase):
    def test_expert_can_reply_to_unlinked_student_who_initiated(self):
        conversation = self.open("student", "expert2", "Cô ơi giúp con")
        message, _ = self.send("expert2", conversation["id"], "Cô đây")
        self.assertEqual(message["content"], "Cô đây")

    def test_no_duplicate_conversation_between_same_pair(self):
        first = self.open("admin", "expert")
        second = self.service.create_conversation(self.db, self.user("expert"), self.ids["admin"])
        self.assertFalse(second["created"])
        self.assertEqual(first["id"], second["conversation"]["id"])
        self.assertEqual(self.db.query(Conversation).count(), 1)

    def test_cannot_message_self_or_missing_or_locked_user(self):
        self.assertChatError(400, "CANNOT_MESSAGE_SELF", self.open, "admin", "admin")
        self.assertChatError(404, "USER_NOT_FOUND", self.service.create_conversation,
                             self.db, self.user("admin"), 99999)
        self.assertChatError(409, "RECIPIENT_INACTIVE", self.open, "expert", "locked_student")

    def test_closed_conversation_blocks_sending(self):
        conversation = self.open("admin", "student", "Chào")
        self.service.set_conversation_active(self.db, self.user("admin"), conversation["id"], False)
        self.assertChatError(409, "CONVERSATION_CLOSED", self.send, "student", conversation["id"])
        detail = self.service.get_conversation(self.db, self.user("student"), conversation["id"])
        self.assertFalse(detail["permission"]["can_send"])

    def test_only_admin_can_close_conversation(self):
        conversation = self.open("student", "expert")
        self.assertChatError(403, "ADMIN_ONLY", self.service.set_conversation_active,
                             self.db, self.user("expert"), conversation["id"], False)

    def test_locked_recipient_blocks_sending(self):
        conversation = self.open("admin", "student", "Chào")
        self.db.query(User).filter(User.id == self.ids["student"]).update({User.is_active: False})
        self.db.commit()
        self.assertChatError(409, "RECIPIENT_INACTIVE", self.send, "admin", conversation["id"])

    def test_role_change_blocks_sending(self):
        conversation = self.open("student", "expert", "Chào cô")
        self.db.query(User).filter(User.id == self.ids["expert"]).update({User.role_id: STUDENT_ROLE_ID})
        self.db.commit()
        self.assertChatError(403, "CHAT_PAIR_NOT_ALLOWED", self.send, "student", conversation["id"])

    def test_empty_conversation_created_by_other_is_hidden_from_list(self):
        self.open("admin", "student")  # Admin tạo nhưng chưa gửi gì
        self.assertEqual(self.service.list_conversations(self.db, self.user("student"), None, 1, 30)["total"], 0)
        self.assertEqual(self.service.list_conversations(self.db, self.user("admin"), None, 1, 30)["total"], 1)


class ContactTests(ChatServiceTestBase):
    def names(self, user_key, role=None, search=None):
        result = self.service.list_contacts(self.db, self.user(user_key), role, search, 1, 50)
        return {item["full_name"] for item in result["items"]}

    def test_student_only_sees_active_experts(self):
        self.assertEqual(self.names("student"), {"Chuyên gia Lan", "Chuyên gia Minh"})
        self.assertChatError(403, "CONTACT_ROLE_NOT_ALLOWED", self.names, "student", "ADMIN")

    def test_expert_sees_admins_and_only_linked_active_students(self):
        self.assertEqual(self.names("expert"), {"Quản trị viên", "Quản trị viên 2", "Học sinh An"})
        self.assertEqual(self.names("expert2", "STUDENT"), set())

    def test_admin_sees_experts_and_students(self):
        # 2 expert + 2 học sinh đang hoạt động (học sinh bị khóa bị loại).
        self.assertEqual(self.names("admin"), {"Chuyên gia Lan", "Chuyên gia Minh", "Học sinh An", "Học sinh Bình"})
        self.assertEqual(self.names("admin", "expert"), {"Chuyên gia Lan", "Chuyên gia Minh"})

    def test_search_escapes_wildcards_and_reports_conversation(self):
        self.assertEqual(self.names("admin", search="%"), set())
        conversation = self.open("admin", "expert")
        items = self.service.list_contacts(self.db, self.user("admin"), "EXPERT", "Lan", 1, 10)["items"]
        self.assertEqual(items[0]["conversation_id"], conversation["id"])


class MessageTests(ChatServiceTestBase):
    def setUp(self):
        super().setUp()
        self.cid = self.open("admin", "expert")["id"]

    def test_client_message_id_is_idempotent(self):
        first, created = self.send("admin", self.cid, "Một lần", client_message_id="client-0001")
        again, created_again = self.send("admin", self.cid, "Một lần", client_message_id="client-0001")
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first["id"], again["id"])
        self.assertEqual(self.db.query(Message).count(), 1)

    def test_client_message_id_cannot_cross_conversations(self):
        other = self.open("admin", "student")["id"]
        self.send("admin", self.cid, client_message_id="client-0002")
        self.assertChatError(409, "CLIENT_ID_CONFLICT", self.send, "admin", other, client_message_id="client-0002")

    def test_cursor_pagination_and_after_id_sync(self):
        ids = [self.send("admin", self.cid, f"tin {i}")[0]["id"] for i in range(5)]
        user = self.user("expert")
        page = self.service.list_messages(self.db, user, self.cid, None, None, 2)
        self.assertEqual([m["id"] for m in page["items"]], ids[3:])
        self.assertTrue(page["has_more"])
        older = self.service.list_messages(self.db, user, self.cid, page["next_before_id"], None, 2)
        self.assertEqual([m["id"] for m in older["items"]], ids[1:3])
        missed = self.service.list_messages(self.db, user, self.cid, None, ids[1], 10)
        self.assertEqual([m["id"] for m in missed["items"]], ids[2:])
        self.assertFalse(missed["has_more"])
        self.assertChatError(400, "INVALID_CURSOR", self.service.list_messages, self.db, user, self.cid, 5, 1, 10)

    def test_reply_must_belong_to_same_conversation(self):
        original, _ = self.send("admin", self.cid, "Câu hỏi")
        reply, _ = self.send("expert", self.cid, "Trả lời", reply_to_message_id=original["id"])
        self.assertEqual(reply["reply_to"]["id"], original["id"])
        other = self.open("admin", "student")["id"]
        self.assertChatError(400, "INVALID_REPLY", self.send, "admin", other, reply_to_message_id=original["id"])

    def test_unread_and_read_watermark(self):
        for text in ("a", "b", "c"):
            self.send("admin", self.cid, text)
        expert = self.user("expert")
        self.assertEqual(self.service.unread_total(self.db, expert), 3)
        self.assertEqual(self.service.unread_total(self.db, self.user("admin")), 0)  # tin của mình
        listed = self.service.list_conversations(self.db, expert, None, 1, 30)["items"][0]
        self.assertEqual(listed["unread_count"], 3)
        result = self.service.mark_read(self.db, expert, self.cid)
        self.assertTrue(result["changed"])
        self.assertEqual(self.service.unread_total(self.db, expert), 0)
        # Không lùi watermark; không vượt quá tin mới nhất.
        self.assertFalse(self.service.mark_read(self.db, expert, self.cid, 1)["changed"])
        self.assertEqual(self.service.mark_read(self.db, expert, self.cid, 10**6)["last_read_message_id"],
                         result["last_read_message_id"])
        detail = self.service.get_conversation(self.db, self.user("admin"), self.cid)
        self.assertEqual(detail["peer_last_read_message_id"], result["last_read_message_id"])

    def test_recall_within_one_hour_clears_content_and_attachments(self):
        message, _ = self.send("admin", self.cid, "Lỡ gửi")
        self.db.add(MessageAttachment(message_id=message["id"], file_name="a.png", object_key="chat/1/1/a.png",
                                      file_type="image", mime_type="image/png", file_size=5))
        self.db.commit()
        self.assertChatError(403, "NOT_MESSAGE_OWNER", self.service.recall_message,
                             self.db, self.user("expert"), message["id"])
        recalled, keys = self.service.recall_message(self.db, self.user("admin"), message["id"])
        self.assertTrue(recalled["is_recalled"])
        self.assertIsNone(recalled["content"])
        self.assertEqual(recalled["attachments"], [])
        self.assertEqual(keys, ["chat/1/1/a.png"])
        self.assertEqual(self.db.query(MessageAttachment).count(), 0)
        self.assertChatError(409, "MESSAGE_ALREADY_RECALLED", self.service.recall_message,
                             self.db, self.user("admin"), message["id"])

    def test_recall_after_one_hour_rejected(self):
        message, _ = self.send("admin", self.cid, "Cũ")
        self.db.query(Message).filter(Message.id == message["id"]).update(
            {Message.created_at: utcnow() - timedelta(hours=1, minutes=1)}
        )
        self.db.commit()
        self.assertChatError(409, "RECALL_WINDOW_EXPIRED", self.service.recall_message,
                             self.db, self.user("admin"), message["id"])

    def test_hide_only_affects_current_user(self):
        message, _ = self.send("admin", self.cid, "Ẩn tôi")
        self.service.hide_message(self.db, self.user("expert"), message["id"])
        self.service.hide_message(self.db, self.user("expert"), message["id"])  # idempotent
        expert_items = self.service.list_messages(self.db, self.user("expert"), self.cid, None, None, 10)["items"]
        admin_items = self.service.list_messages(self.db, self.user("admin"), self.cid, None, None, 10)["items"]
        self.assertEqual(expert_items, [])
        self.assertEqual(len(admin_items), 1)
        self.assertEqual(self.service.unread_total(self.db, self.user("expert")), 0)

    def test_search_messages(self):
        self.send("admin", self.cid, "Lịch họp thứ hai")
        self.send("admin", self.cid, "Không liên quan")
        self.send("admin", self.cid, "100% hoàn thành")
        found = self.service.search_messages(self.db, self.user("expert"), self.cid, "họp", 10)
        self.assertEqual([m["content"] for m in found], ["Lịch họp thứ hai"])
        self.assertEqual(len(self.service.search_messages(self.db, self.user("expert"), self.cid, "0%", 10)), 1)

    def test_timestamps_serialized_as_utc(self):
        message, _ = self.send("admin", self.cid)
        self.assertTrue(message["created_at"].endswith("Z"))

    def test_delivered_watermark_only_moves_forward(self):
        first, _ = self.send("admin", self.cid, "1")
        second, _ = self.send("admin", self.cid, "2")
        result = self.service.mark_delivered(self.db, self.ids["expert"], self.cid, second["id"])
        self.assertEqual(result["last_delivered_message_id"], second["id"])
        self.assertIsNone(self.service.mark_delivered(self.db, self.ids["expert"], self.cid, first["id"]))
        self.assertIsNone(self.service.mark_delivered(self.db, self.ids["student2"], self.cid, second["id"]))  # không phải thành viên
        detail = self.service.get_conversation(self.db, self.user("admin"), self.cid)
        self.assertEqual(detail["peer_last_delivered_message_id"], second["id"])

    def test_read_implies_delivered(self):
        message, _ = self.send("admin", self.cid)
        self.service.mark_read(self.db, self.user("expert"), self.cid)
        detail = self.service.get_conversation(self.db, self.user("admin"), self.cid)
        self.assertEqual(detail["peer_last_delivered_message_id"], message["id"])

    def test_mark_all_delivered_only_for_messages_from_others(self):
        other = self.open("admin", "student")["id"]
        self.send("admin", self.cid, "cho expert")
        self.send("admin", other, "cho student")
        changes = self.service.mark_all_delivered(self.db, self.ids["expert"])
        self.assertEqual([change["conversation_id"] for change in changes], [self.cid])
        self.assertEqual(set(changes[0]["participant_ids"]), {self.ids["admin"], self.ids["expert"]})
        self.assertEqual(self.service.mark_all_delivered(self.db, self.ids["expert"]), [])  # idempotent
        self.assertEqual(self.service.mark_all_delivered(self.db, self.ids["admin"]), [])  # tin của chính mình

    def test_already_read_messages_are_not_redelivered(self):
        self.send("admin", self.cid, "đã đọc rồi")
        participant = self.service.repository.get_participant(self.db, self.cid, self.ids["expert"])
        participant.last_read_message_id = self.db.query(Message).order_by(Message.id.desc()).first().id
        participant.last_delivered_message_id = None  # dữ liệu cũ: có "đã đọc" nhưng chưa có "đã nhận"
        self.db.commit()
        self.assertEqual(self.service.mark_all_delivered(self.db, self.ids["expert"]), [])


if __name__ == "__main__":
    unittest.main()
