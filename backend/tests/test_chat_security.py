"""Test các lớp bảo mật của chat: rate limit, lọc ký tự điều khiển, giới hạn kết nối,
ngắt kết nối khi tài khoản bị khóa/đổi role.

Chạy: venv\\Scripts\\python -m unittest tests.test_chat_security   (trong thư mục backend)
"""
import unittest

from pydantic import ValidationError

from app.controller.admin_user_controller import admin_user_router
from app.core.rate_limiter import RateLimiter
from app.core.roles import EXPERT_ROLE_ID
from app.models.message import Message
from app.models.user import User
from app.repository.chat_repository import ChatRepository, like_pattern
from app.schemas.chat_schema import SendMessageSchema
from app.service.chat_service import ChatRateLimits, ChatService, chat_service
from app.utils.text import strip_control_chars
from tests.chat_fixtures import load_user, make_session_factory, seed_users
from tests.test_chat_ws import ChatWsTestBase, expect, expect_close, expect_none


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class RateLimiterTests(unittest.TestCase):
    def test_sliding_window(self):
        clock = FakeClock()
        limiter = RateLimiter(3, 10, clock=clock)
        self.assertEqual([limiter.check("u") for _ in range(3)], [None, None, None])
        self.assertAlmostEqual(limiter.check("u"), 10.0)
        self.assertIsNone(limiter.check("other"))  # key độc lập
        clock.now += 4
        self.assertAlmostEqual(limiter.check("u"), 6.0)
        clock.now += 6.01
        self.assertIsNone(limiter.check("u"))  # lượt đầu đã trượt khỏi cửa sổ

    def test_forget_and_cleanup(self):
        clock = FakeClock()
        limiter = RateLimiter(1, 5, clock=clock)
        limiter.check("a")
        limiter.forget("a")
        self.assertIsNone(limiter.check("a"))
        limiter.check("b")
        clock.now += 20
        limiter.check("c")  # kích hoạt dọn key cũ
        self.assertNotIn("b", limiter._hits)


class SanitizationTests(unittest.TestCase):
    def test_strip_control_chars(self):
        self.assertEqual(strip_control_chars("a\x00b\x07c\x1bd\x7fe\x85f"), "abcdef")
        self.assertEqual(strip_control_chars("dòng 1\r\ndòng 2\rdòng 3\tx"), "dòng 1\ndòng 2\ndòng 3\tx")
        self.assertEqual(strip_control_chars("Tiếng Việt 😀 có dấu"), "Tiếng Việt 😀 có dấu")

    def test_message_schema_removes_nul_and_rejects_invisible_only(self):
        self.assertEqual(SendMessageSchema(content="  xin\x00 chào ").content, "xin chào")
        with self.assertRaises(ValidationError):
            SendMessageSchema(content="\x00\x01\x02")

    def test_like_pattern_strips_nul(self):
        self.assertEqual(like_pattern("a\x00%_"), "%a\\%\\_%")


class ServiceRateLimitTests(unittest.TestCase):
    def setUp(self):
        self.Session = make_session_factory()
        self.db = self.Session()
        self.ids = seed_users(self.db)
        self.service = ChatService(
            repository=ChatRepository(),
            avatar_resolver=lambda *_: None,
            limits=ChatRateLimits(send_message=RateLimiter(3, 60), search=RateLimiter(2, 60)),
        )
        self.admin = load_user(self.db, self.ids["admin"])
        self.cid = self.service.create_conversation(self.db, self.admin, self.ids["expert"])["conversation"]["id"]

    def tearDown(self):
        self.db.close()
        self.Session.kw["bind"].dispose()

    def test_send_rate_limit_and_retry_after(self):
        for i in range(3):
            self.service.send_text_message(self.db, self.admin, self.cid, f"tin {i}", client_message_id=f"rl-{i:06d}")
        with self.assertRaises(Exception) as ctx:
            self.service.send_text_message(self.db, self.admin, self.cid, "quá nhanh")
        self.assertEqual((ctx.exception.status_code, ctx.exception.code), (429, "RATE_LIMITED"))
        self.assertGreater(ctx.exception.retry_after, 0)
        self.assertEqual(self.db.query(Message).count(), 3)
        # Gửi lại tin cũ (reconnect) không bị chặn và không tạo bản sao.
        message, created = self.service.send_text_message(
            self.db, self.admin, self.cid, "tin 0", client_message_id="rl-000000"
        )
        self.assertFalse(created)
        # Người khác không bị ảnh hưởng.
        expert = load_user(self.db, self.ids["expert"])
        self.assertTrue(self.service.send_text_message(self.db, expert, self.cid, "ok")[1])

    def test_search_rate_limit_and_control_char_query(self):
        self.assertEqual(self.service.search_messages(self.db, self.admin, self.cid, "\x00\x00", 10), [])
        self.service.search_messages(self.db, self.admin, self.cid, "abc", 10)
        with self.assertRaises(Exception) as ctx:
            self.service.search_messages(self.db, self.admin, self.cid, "abc", 10)
        self.assertEqual(ctx.exception.status_code, 429)


class RestSecurityTests(ChatWsTestBase):
    def test_rest_returns_429_with_retry_after(self):
        cid = self.open_conversation("admin", "expert")  # tin đầu tiên = lượt 1
        client = self.rest("admin")
        statuses = [
            client.post(f"/api/chat/conversations/{cid}/messages", json={"content": f"{i}"}).status_code
            for i in range(10)
        ]
        self.assertEqual(statuses[:9], [200] * 9)
        limited = client.post(f"/api/chat/conversations/{cid}/messages", json={"content": "x"})
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.json()["detail"]["code"], "RATE_LIMITED")
        self.assertGreaterEqual(int(limited.headers["Retry-After"]), 1)

    def test_rest_and_websocket_share_send_limit(self):
        cid = self.open_conversation("admin", "expert")
        ws = self.online("admin")
        # Gateway trong test dùng ChatService riêng → ghép chung bộ đếm như môi trường thật,
        # nơi REST và WebSocket cùng dùng chat_service.
        self.gateway.service.limits = chat_service.limits
        for i in range(9):
            self.rest("admin").post(f"/api/chat/conversations/{cid}/messages", json={"content": f"{i}"})
        self.ws_send(ws, cid, "qua websocket", request_id="rl")
        error = expect(ws, "error", code="RATE_LIMITED")
        self.assertEqual(error["request_id"], "rl")
        self.assertGreater(error["data"]["retry_after"], 0)

    def test_nul_content_is_sanitized_not_500(self):
        cid = self.open_conversation("admin", "expert")
        response = self.rest("admin").post(
            f"/api/chat/conversations/{cid}/messages", json={"content": "a\u0000b"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["content"], "ab")
        search = self.rest("admin").get(f"/api/chat/conversations/{cid}/messages/search", params={"q": "\x00ab"})
        self.assertEqual(search.status_code, 200)


class ConnectionLimitTests(ChatWsTestBase):
    gateway_options = {
        "max_connections_per_user": 2,
        "frame_limiter": RateLimiter(5, 10),
        "typing_limiter": RateLimiter(1, 10),
        "presence_limiter": RateLimiter(1, 10),
    }

    def test_too_many_connections_rejected(self):
        self.online("admin")
        self.online("admin")
        third = self.connect("admin")
        expect(third, "error", code="TOO_MANY_CONNECTIONS")
        expect_close(third, 4429)

    def test_frame_flood_closes_connection(self):
        ws = self.online("admin")
        for _ in range(6):
            ws.send_json({"event": "ping"})
        expect(ws, "error", code="RATE_LIMITED")
        expect_close(ws, 4429)

    def test_typing_flood_silently_dropped_and_presence_limited(self):
        cid = self.open_conversation("student", "expert")
        student_ws, expert_ws = self.online("student"), self.online("expert")
        student_ws.send_json({"event": "typing.start", "data": {"conversation_id": cid}})
        expect(expert_ws, "typing.start")
        student_ws.send_json({"event": "typing.stop", "data": {"conversation_id": cid}})
        expect(expert_ws, "typing.stop")
        student_ws.send_json({"event": "typing.start", "data": {"conversation_id": cid}})
        expect_none(expert_ws, "typing.start")
        expect_none(student_ws, "error", wait=0.2)

        student_ws.send_json({"event": "presence.query", "data": {"user_ids": []}})
        expect(student_ws, "user.presence")
        student_ws.send_json({"event": "presence.query", "data": {"user_ids": []}})
        expect(student_ws, "error", code="RATE_LIMITED")


class AccountChangeTests(ChatWsTestBase):
    gateway_options = {"revalidate_interval": 0.3}
    extra_routers = (admin_user_router,)

    def _update_user(self, key, **values):
        with self.Session() as db:
            db.query(User).filter(User.id == self.ids[key]).update(values)
            db.commit()

    def test_listening_socket_closed_when_account_disabled(self):
        ws = self.online("student")
        self._update_user("student", is_active=False)  # không gửi event nào
        expect(ws, "error", timeout=2, code="ACCOUNT_DISABLED")
        expect_close(ws, 4403)

    def test_socket_closed_when_role_changes(self):
        ws = self.online("student")
        self._update_user("student", role_id=EXPERT_ROLE_ID)  # ví dụ được duyệt lên Expert
        expect(ws, "error", timeout=2, code="ACCOUNT_CHANGED")
        expect_close(ws, 4401)

    def test_admin_deactivate_disconnects_immediately(self):
        self.gateway.revalidate_interval = 60  # chứng minh ngắt là do hook, không phải kiểm tra định kỳ
        tab1, tab2 = self.online("expert"), self.online("expert")
        response = self.rest("admin").patch(f"/api/admin/users/{self.ids['expert']}/deactivate")
        self.assertEqual(response.status_code, 200, response.text)
        for tab in (tab1, tab2):
            expect(tab, "error", timeout=1, code="ACCOUNT_DISABLED")
            expect_close(tab, 4403, timeout=1)


if __name__ == "__main__":
    unittest.main()
