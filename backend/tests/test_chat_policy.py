"""Test ma trận phân quyền nhắn tin (logic thuần).

Chạy: venv\\Scripts\\python -m unittest tests.test_chat_policy   (trong thư mục backend)
"""
import unittest
from datetime import datetime, timedelta

from app.service import chat_policy as policy
from app.service.chat_policy import ChatError

A, E, S = "ADMIN", "EXPERT", "STUDENT"


class ChatPolicyTests(unittest.TestCase):
    EXPECTED_STATUS = {"MESSAGE_ALREADY_RECALLED": 409, "RECALL_WINDOW_EXPIRED": 409}

    def assertDenied(self, code, fn, *args, **kwargs):
        with self.assertRaises(ChatError) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)
        self.assertEqual(ctx.exception.status_code, self.EXPECTED_STATUS.get(code, 403))

    def test_initiate_matrix(self):
        allowed = [(A, E), (A, S), (E, A), (S, E)]
        for initiator, target in allowed:
            with self.subTest(initiator=initiator, target=target):
                self.assertIsNotNone(policy.ensure_can_initiate(initiator, target, has_teaching_link=False))
        self.assertEqual(policy.ensure_can_initiate(E, S, has_teaching_link=True), "EXPERT_STUDENT")

    def test_student_cannot_initiate_admin(self):
        self.assertDenied("STUDENT_CANNOT_INITIATE_ADMIN", policy.ensure_can_initiate, S, A, has_teaching_link=True)

    def test_expert_needs_teaching_link_to_initiate_student(self):
        self.assertDenied("STUDENT_NOT_ASSIGNED", policy.ensure_can_initiate, E, S, has_teaching_link=False)

    def test_same_role_or_unknown_role_denied(self):
        for initiator, target in [(A, A), (E, E), (S, S), (None, E), (A, "GUEST")]:
            with self.subTest(initiator=initiator, target=target):
                self.assertDenied("CHAT_PAIR_NOT_ALLOWED", policy.ensure_can_initiate,
                                  initiator, target, has_teaching_link=True)

    def test_student_reply_to_admin_only_when_admin_created(self):
        base = dict(sender_role=S, peer_role=A, peer_id=1, conversation_type="ADMIN_STUDENT", has_teaching_link=False)
        policy.ensure_can_send(**base, created_by=1)
        self.assertDenied("STUDENT_CANNOT_INITIATE_ADMIN", policy.ensure_can_send, **base, created_by=99)
        self.assertDenied("STUDENT_CANNOT_INITIATE_ADMIN", policy.ensure_can_send, **base, created_by=None)

    def test_expert_reply_to_student_who_initiated(self):
        base = dict(sender_role=E, peer_role=S, peer_id=5, conversation_type="EXPERT_STUDENT", has_teaching_link=False)
        policy.ensure_can_send(**base, created_by=5)  # học sinh khởi tạo → được trả lời
        self.assertDenied("STUDENT_NOT_ASSIGNED", policy.ensure_can_send, **base, created_by=3)

    def test_role_change_invalidates_conversation(self):
        self.assertDenied("CHAT_PAIR_NOT_ALLOWED", policy.ensure_can_send, sender_role=S, peer_role=S, peer_id=2,
                          conversation_type="EXPERT_STUDENT", created_by=2, has_teaching_link=False)

    def test_contact_roles(self):
        self.assertEqual(set(policy.contact_roles(A)), {E, S})
        self.assertEqual(set(policy.contact_roles(E)), {A, S})
        self.assertEqual(policy.contact_roles(S), (E,))
        self.assertEqual(policy.contact_roles(None), ())

    def test_recall_rules(self):
        now = datetime(2026, 12, 1, 10, 0, 0)
        ok = dict(sender_id=1, user_id=1, is_recalled=False, now=now)
        policy.ensure_can_recall(**ok, created_at=now - timedelta(minutes=59))
        self.assertDenied("RECALL_WINDOW_EXPIRED", policy.ensure_can_recall, **ok,
                          created_at=now - timedelta(hours=1, seconds=1))
        self.assertDenied("NOT_MESSAGE_OWNER", policy.ensure_can_recall, sender_id=2, user_id=1,
                          is_recalled=False, now=now, created_at=now)
        self.assertDenied("MESSAGE_ALREADY_RECALLED", policy.ensure_can_recall, sender_id=1, user_id=1,
                          is_recalled=True, now=now, created_at=now)


if __name__ == "__main__":
    unittest.main()
