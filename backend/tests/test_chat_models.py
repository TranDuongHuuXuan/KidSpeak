"""Test tầng model của hệ thống chat trên SQLite in-memory.

Chạy: venv\\Scripts\\python -m unittest tests.test_chat_models   (trong thư mục backend)
"""
import unittest

from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  — đăng ký mọi model vào Base.metadata
from app.core.database import Base
from app.core.roles import ADMIN_ROLE_ID, EXPERT_ROLE_ID
from app.models.conversation import (
    CONVERSATION_ADMIN_EXPERT,
    Conversation,
    direct_key_for,
)
from app.models.conversation_participant import ConversationParticipant
from app.models.message import Message
from app.models.message_attachment import MessageAttachment
from app.models.role import Role
from app.models.user import User


class ChatModelTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")

        @event.listens_for(engine, "connect")
        def _enable_fk(dbapi_connection, _record):
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        self.db.add_all([
            Role(id=ADMIN_ROLE_ID, name="ADMIN"),
            Role(id=EXPERT_ROLE_ID, name="EXPERT"),
        ])
        self.admin = User(full_name="Admin", email="a@x.vn", password="x", role_id=ADMIN_ROLE_ID)
        self.expert = User(full_name="Expert", email="e@x.vn", password="x", role_id=EXPERT_ROLE_ID)
        self.db.add_all([self.admin, self.expert])
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def _conversation(self):
        conversation = Conversation(
            conversation_type=CONVERSATION_ADMIN_EXPERT,
            direct_key=direct_key_for(self.admin.id, self.expert.id),
            created_by=self.admin.id,
        )
        conversation.participants = [
            ConversationParticipant(user_id=self.admin.id),
            ConversationParticipant(user_id=self.expert.id),
        ]
        self.db.add(conversation)
        self.db.commit()
        return conversation

    def test_direct_key_is_order_independent(self):
        self.assertEqual(direct_key_for(7, 3), "3:7")
        self.assertEqual(direct_key_for(3, 7), direct_key_for(7, 3))

    def test_duplicate_direct_conversation_rejected(self):
        self._conversation()
        self.db.add(Conversation(
            conversation_type=CONVERSATION_ADMIN_EXPERT,
            direct_key=direct_key_for(self.expert.id, self.admin.id),
        ))
        with self.assertRaises(IntegrityError):
            self.db.commit()

    def test_last_message_and_attachment_relationships(self):
        conversation = self._conversation()
        message = Message(conversation_id=conversation.id, sender_id=self.admin.id, content="Xin chào")
        message.attachments = [MessageAttachment(
            file_name="a.png", object_key="chat/1/1/x.png",
            file_type="image", mime_type="image/png", file_size=10,
        )]
        self.db.add(message)
        self.db.flush()
        conversation.last_message_id = message.id
        self.db.commit()
        self.db.refresh(conversation)
        self.assertEqual(conversation.last_message.content, "Xin chào")
        self.assertEqual(len(conversation.last_message.attachments), 1)
        self.assertFalse(message.is_recalled)
        self.assertEqual(message.message_type, "text")

    def test_client_message_id_unique_per_sender(self):
        conversation = self._conversation()
        self.db.add(Message(conversation_id=conversation.id, sender_id=self.admin.id,
                            content="1", client_message_id="abc"))
        self.db.add(Message(conversation_id=conversation.id, sender_id=self.expert.id,
                            content="2", client_message_id="abc"))
        self.db.commit()  # khác người gửi → hợp lệ
        self.db.add(Message(conversation_id=conversation.id, sender_id=self.admin.id,
                            content="3", client_message_id="abc"))
        with self.assertRaises(IntegrityError):
            self.db.commit()

    def test_invalid_message_type_rejected(self):
        conversation = self._conversation()
        self.db.add(Message(conversation_id=conversation.id, sender_id=self.admin.id,
                            message_type="video", content="x"))
        with self.assertRaises(IntegrityError):
            self.db.commit()


if __name__ == "__main__":
    unittest.main()
