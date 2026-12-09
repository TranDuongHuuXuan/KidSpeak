"""Test WebSocket chat realtime (JWT thật, DB SQLite, REST + WS cùng một event loop).

Chạy: venv\\Scripts\\python -m unittest tests.test_chat_ws   (trong thư mục backend)
"""
import json
import os
import tempfile
import time
import unittest

import anyio
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from jose import jwt
from starlette.websockets import WebSocketDisconnect

from app.config.config import settings
from app.controller.chat_controller import chat_router
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.message import Message
from app.models.user import User
from app.realtime.chat_gateway import ChatGateway
from app.realtime.chat_notifier import chat_notifier
from app.realtime.connection_manager import connection_manager
from app.realtime.chat_delivery import chat_delivery
from app.service.chat_service import ChatService, chat_service
from app.models.system_setting import SystemSetting
from app.service.system_settings_service import default_config, system_settings_service
from app.utils.auth import generate_token
from tests.chat_fixtures import load_user, make_session_factory, seed_users

ORIGIN = "http://localhost:5173"


def recv(ws, timeout=3.0):
    """Nhận một frame từ server; báo lỗi thay vì treo nếu quá thời gian."""
    async def _receive():
        with anyio.fail_after(timeout):
            return await ws._send_rx.receive()
    return ws.portal.call(_receive)


def expect(ws, event, timeout=3.0, **match):
    """Đợi event có tên `event` (bỏ qua event khác), kiểm tra thêm các trường trong data."""
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AssertionError(f"Không nhận được event {event}")
        message = recv(ws, remaining)
        if message["type"] == "websocket.close":
            raise AssertionError(f"Socket đóng ({message.get('code')}) khi đang đợi {event}")
        payload = anyio_json(message)
        if payload["event"] == event and all(payload["data"].get(k) == v for k, v in match.items()):
            return payload


def expect_none(ws, event, wait=0.4):
    """Khẳng định KHÔNG nhận được event trong khoảng `wait` giây."""
    try:
        while True:
            message = recv(ws, wait)
            if message["type"] == "websocket.close":
                return
            if anyio_json(message)["event"] == event:
                raise AssertionError(f"Không mong đợi event {event}")
    except TimeoutError:
        return


def expect_close(ws, code, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        message = recv(ws, deadline - time.monotonic())
        if message["type"] == "websocket.close":
            assert message["code"] == code, f"close code {message['code']} != {code}"
            return
    raise AssertionError("Socket không bị đóng")


def anyio_json(message):
    return json.loads(message["text"])


class ChatWsTestBase(unittest.TestCase):
    """App test gồm REST chat + WebSocket gateway; lớp con có thể đổi tham số gateway."""

    gateway_options: dict = {}
    extra_routers: tuple = ()

    def setUp(self):
        chat_service.limits.reset()
        workdir = tempfile.TemporaryDirectory()
        self.addCleanup(workdir.cleanup)
        Session = make_session_factory(os.path.join(workdir.name, "chat.db"))
        # Luồng REST ghi nhận "đã nhận" qua chat_delivery toàn cục → trỏ về DB test.
        original_factory = chat_delivery.session_factory
        chat_delivery.session_factory = Session
        self.addCleanup(setattr, chat_delivery, "session_factory", original_factory)
        db = Session()
        self.ids = seed_users(db)
        self.users = {key: load_user(db, user_id) for key, user_id in self.ids.items()}
        db.close()
        self.Session = Session
        self.current = None

        self.gateway = ChatGateway(
            manager=connection_manager,
            notifier=chat_notifier,
            service=ChatService(avatar_resolver=lambda *_: None),
            session_factory=Session,
            allowed_origins=lambda: [ORIGIN],
            auth_timeout=1.0,
            idle_timeout=5.0,
            offline_grace=0.3,
            typing_ttl=0.4,
            **self.gateway_options,
        )
        app = FastAPI()
        app.include_router(chat_router, prefix="/api")
        for router in self.extra_routers:
            app.include_router(router, prefix="/api")

        @app.websocket("/api/ws/chat")
        async def socket(websocket: WebSocket):
            await self.gateway.handle(websocket)

        def override_db():
            session = Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: self.current
        self.client = TestClient(app)
        self.client.__enter__()  # dùng chung một event loop cho REST và WS
        self.addCleanup(self.client.__exit__, None, None, None)
        self.addCleanup(Session.kw["bind"].dispose)

    # ── helpers ──────────────────────────────────────────────────────────────
    def token(self, key, **claims):
        return generate_token({"sub": str(self.ids[key]), "role": "X", **claims})

    def connect(self, key, token=None, headers=None):
        ws = self.client.websocket_connect("/api/ws/chat", headers=headers or {"origin": ORIGIN})
        ws.__enter__()
        self.addCleanup(self._safe_exit, ws)
        ws.send_json({"event": "auth", "data": {"token": token or self.token(key)}})
        return ws

    @staticmethod
    def _safe_exit(ws):
        try:
            ws.__exit__(None, None, None)
        except Exception:
            pass

    def online(self, key):
        ws = self.connect(key)
        expect(ws, "connected")
        return ws

    def rest(self, key):
        self.current = self.users[key]
        return self.client

    def open_conversation(self, initiator, recipient, message="Xin chào"):
        response = self.rest(initiator).post(
            "/api/chat/conversations",
            json={"recipient_id": self.ids[recipient], "initial_message": message},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["data"]["conversation"]["id"]

    def ws_send(self, ws, conversation_id, content, client_message_id=None, request_id="r1"):
        data = {"conversation_id": conversation_id, "content": content}
        if client_message_id:
            data["client_message_id"] = client_message_id
        ws.send_json({"event": "message.send", "data": data, "request_id": request_id})


class ChatWebSocketTests(ChatWsTestBase):
    # ── Authentication ───────────────────────────────────────────────────────
    def test_connect_with_valid_jwt(self):
        ws = self.connect("expert")
        connected = expect(ws, "connected")
        self.assertEqual(connected["data"]["user"]["id"], self.ids["expert"])
        self.assertEqual(connected["data"]["user"]["role"], "EXPERT")
        self.assertTrue(connected["timestamp"].endswith("Z"))
        ws.send_json({"event": "ping", "request_id": "p1"})
        self.assertEqual(expect(ws, "pong")["request_id"], "p1")

    def test_invalid_jwt_rejected(self):
        ws = self.connect("expert", token="not-a-jwt")
        expect_close(ws, 4401)

    def test_jwt_signed_with_wrong_key_rejected(self):
        forged = jwt.encode({"sub": str(self.ids["admin"]), "exp": int(time.time()) + 600}, "x" * 40, "HS256")
        expect_close(self.connect("admin", token=forged), 4401)

    def test_missing_auth_frame_times_out(self):
        ws = self.client.websocket_connect("/api/ws/chat", headers={"origin": ORIGIN})
        ws.__enter__()
        self.addCleanup(self._safe_exit, ws)
        expect_close(ws, 4401)

    def test_locked_account_rejected(self):
        expect_close(self.connect("locked_student"), 4403)

    def test_chat_disabled_by_admin_rejects_students_and_experts(self):
        config = default_config()
        config["features"]["chat"] = {"state": "off", "message": "Tạm khóa tin nhắn"}
        with self.Session() as db:
            db.add(SystemSetting(key="system_config", value=config))
            db.commit()
        system_settings_service.invalidate()
        self.addCleanup(system_settings_service.invalidate)

        ws = self.connect("student")
        expect(ws, "error", code="FEATURE_DISABLED")
        expect_close(ws, 4503)  # khác 4403 (tài khoản bị khóa) để client không đăng xuất
        expect(self.connect("admin"), "connected")  # Admin luôn dùng được

    def test_foreign_origin_rejected_before_accept(self):
        with self.assertRaises(WebSocketDisconnect) as ctx:
            with self.client.websocket_connect("/api/ws/chat", headers={"origin": "http://evil.test"}):
                pass
        self.assertEqual(ctx.exception.code, 4403)

    def test_token_expiry_closes_socket(self):
        short = jwt.encode(
            {"sub": str(self.ids["expert"]), "exp": int(time.time()) + 1},
            settings.SECRET_KEY, settings.ALGORITHM,
        )
        ws = self.connect("expert", token=short)
        expect(ws, "connected")
        expect(ws, "error", timeout=3, code="TOKEN_EXPIRED")
        expect_close(ws, 4401)

    def test_disabled_account_mid_session_is_disconnected(self):
        cid = self.open_conversation("admin", "student")
        ws = self.online("student")
        with self.Session() as db:
            db.query(User).filter(User.id == self.ids["student"]).update({User.is_active: False})
            db.commit()
        self.ws_send(ws, cid, "còn gửi được không?")
        expect(ws, "error", code="ACCOUNT_DISABLED")
        expect_close(ws, 4403)

    # ── Messaging ────────────────────────────────────────────────────────────
    def test_realtime_send_and_receive_persisted(self):
        admin_ws = self.online("admin")
        expert_ws = self.online("expert")
        cid = self.open_conversation("admin", "expert", "Chào chuyên gia")
        created = expect(expert_ws, "conversation.created")
        self.assertEqual(created["data"]["conversation"]["peer"]["id"], self.ids["admin"])
        self.assertEqual(expect(expert_ws, "message.new")["data"]["message"]["content"], "Chào chuyên gia")
        # Tin gửi qua REST cũng được đồng bộ tới các tab đang mở của chính người gửi.
        self.assertEqual(expect(admin_ws, "message.new")["data"]["message"]["sender_id"], self.ids["admin"])

        self.ws_send(expert_ws, cid, "Chào admin", client_message_id="cmid-0001", request_id="req-9")
        ack = expect(expert_ws, "message.ack")
        self.assertEqual(ack["request_id"], "req-9")
        self.assertTrue(ack["data"]["created"])
        received = expect(admin_ws, "message.new")
        self.assertEqual(received["data"]["message"]["sender_id"], self.ids["expert"])
        self.assertEqual(received["message_id"], ack["message_id"])
        with self.Session() as db:
            self.assertEqual(db.query(Message).filter(Message.id == ack["message_id"]).one().content, "Chào admin")

    def test_multiple_tabs_receive_and_sender_tab_not_duplicated(self):
        cid = self.open_conversation("admin", "expert")
        tab1, tab2 = self.online("admin"), self.online("admin")
        expert_ws = self.online("expert")
        self.ws_send(expert_ws, cid, "Gửi cả hai tab")
        expect(tab1, "message.new")
        expect(tab2, "message.new")
        self.ws_send(tab1, cid, "Từ tab 1")
        expect(tab1, "message.ack")
        expect_none(tab1, "message.new")  # tab gửi chỉ nhận ack
        self.assertEqual(expect(tab2, "message.new")["data"]["message"]["content"], "Từ tab 1")
        self.assertEqual(connection_manager.connection_count(self.ids["admin"]), 2)

    def test_resend_same_client_id_does_not_duplicate(self):
        cid = self.open_conversation("admin", "expert")
        admin_ws, expert_ws = self.online("admin"), self.online("expert")
        self.ws_send(expert_ws, cid, "Một lần", client_message_id="dup-00001")
        first = expect(expert_ws, "message.ack")
        expect(admin_ws, "message.new")
        self.ws_send(expert_ws, cid, "Một lần", client_message_id="dup-00001")  # gửi lại sau reconnect
        second = expect(expert_ws, "message.ack")
        self.assertFalse(second["data"]["created"])
        self.assertEqual(first["message_id"], second["message_id"])
        expect_none(admin_ws, "message.new")

    def test_offline_recipient_gets_history_after_reconnect(self):
        cid = self.open_conversation("admin", "expert", "Bạn đang offline")
        expert_ws = self.online("expert")
        self.assertEqual(
            self.rest("expert").get("/api/chat/unread-count").json()["data"]["unread_count"], 1
        )
        history = self.rest("expert").get(f"/api/chat/conversations/{cid}/messages").json()["data"]["items"]
        self.assertEqual(history[-1]["content"], "Bạn đang offline")
        expect_none(expert_ws, "message.new")

    def test_student_cannot_bypass_rules_over_websocket(self):
        cid = self.open_conversation("admin", "expert", "Riêng tư")
        student_ws = self.online("student")
        self.ws_send(student_ws, cid, "chen ngang")
        expect(student_ws, "error", code="CONVERSATION_NOT_FOUND")
        student_ws.send_json({"event": "typing.start", "data": {"conversation_id": cid}})
        expect(student_ws, "error", code="CONVERSATION_NOT_FOUND")
        # Không có đường WS để tạo hội thoại; payload thừa (sender_id) bị từ chối.
        student_ws.send_json({"event": "message.send", "data": {
            "conversation_id": cid, "content": "x", "sender_id": self.ids["admin"]}})
        expect(student_ws, "error", code="VALIDATION_ERROR")

    def test_invalid_frames_keep_connection_open(self):
        ws = self.online("admin")
        ws.send_text("{not json")
        expect(ws, "error", code="INVALID_FRAME")
        ws.send_json({"event": "conversation.delete_all"})
        expect(ws, "error", code="UNKNOWN_EVENT")
        ws.send_json({"event": "ping"})
        expect(ws, "pong")

    def test_oversized_frame_closes_socket(self):
        ws = self.online("admin")
        ws.send_text('{"event":"ping","data":{"x":"' + "a" * 40000 + '"}}')
        expect_close(ws, 1009)

    def test_rest_recall_and_hide_broadcast(self):
        cid = self.open_conversation("admin", "expert", "Sẽ thu hồi")
        admin_ws, expert_ws = self.online("admin"), self.online("expert")
        message_id = self.rest("admin").get(f"/api/chat/conversations/{cid}/messages").json()["data"]["items"][0]["id"]
        self.rest("admin").post(f"/api/chat/messages/{message_id}/recall")
        recalled = expect(expert_ws, "message.recalled")
        self.assertIsNone(recalled["data"]["message"]["content"])
        expect(admin_ws, "message.recalled")
        self.rest("expert").delete(f"/api/chat/messages/{message_id}")
        expect(expert_ws, "message.deleted")
        expect_none(admin_ws, "message.deleted")

    # ── Typing ───────────────────────────────────────────────────────────────
    def test_typing_indicator_with_auto_stop(self):
        cid = self.open_conversation("student", "expert")
        student_ws, expert_ws = self.online("student"), self.online("expert")
        student_ws.send_json({"event": "typing.start", "data": {"conversation_id": cid}})
        start = expect(expert_ws, "typing.start", user_id=self.ids["student"])
        self.assertEqual(start["conversation_id"], cid)
        expect(expert_ws, "typing.stop", timeout=2, user_id=self.ids["student"])  # tự dừng sau typing_ttl
        expect_none(student_ws, "typing.start")  # không gửi lại cho chính mình

    def test_typing_stop_when_message_sent(self):
        cid = self.open_conversation("student", "expert")
        student_ws, expert_ws = self.online("student"), self.online("expert")
        student_ws.send_json({"event": "typing.start", "data": {"conversation_id": cid}})
        expect(expert_ws, "typing.start")
        self.ws_send(student_ws, cid, "Xong rồi")
        expect(expert_ws, "message.new")
        expect(expert_ws, "typing.stop", timeout=0.3)

    # ── Presence ─────────────────────────────────────────────────────────────
    def test_presence_online_offline_only_to_peers(self):
        self.open_conversation("admin", "expert")
        admin_ws = self.online("admin")
        stranger_ws = self.online("student2")
        expert_ws = self.connect("expert")
        connected = expect(expert_ws, "connected")
        self.assertIn(self.ids["admin"], connected["data"]["online_user_ids"])
        self.assertNotIn(self.ids["student2"], connected["data"]["online_user_ids"])
        expect(admin_ws, "user.online", user_id=self.ids["expert"])
        expect_none(stranger_ws, "user.online")

        expert_ws.close()
        expect(admin_ws, "user.offline", timeout=2, user_id=self.ids["expert"])
        self.assertFalse(connection_manager.is_online(self.ids["expert"]))

    def test_offline_only_after_last_tab_closes(self):
        self.open_conversation("admin", "expert")
        admin_ws = self.online("admin")
        tab1, tab2 = self.online("expert"), self.online("expert")
        expect(admin_ws, "user.online")
        tab1.close()
        expect_none(admin_ws, "user.offline", wait=0.6)
        tab2.close()
        expect(admin_ws, "user.offline", timeout=2)

    def test_quick_reconnect_does_not_flap(self):
        self.open_conversation("admin", "expert")
        admin_ws = self.online("admin")
        first = self.online("expert")
        expect(admin_ws, "user.online")
        first.close()
        self.online("expert")  # kết nối lại trong thời gian ân hạn
        expect_none(admin_ws, "user.offline", wait=0.6)
        expect_none(admin_ws, "user.online", wait=0.1)

    def test_presence_query_limited_to_peers(self):
        self.open_conversation("admin", "expert")
        self.online("admin")
        self.online("student2")
        expert_ws = self.online("expert")
        expert_ws.send_json({"event": "presence.query", "request_id": "q",
                             "data": {"user_ids": [self.ids["admin"], self.ids["student2"]]}})
        users = expect(expert_ws, "user.presence")["data"]["users"]
        self.assertEqual(users, [{"user_id": self.ids["admin"], "online": True}])

    # ── Read receipt ─────────────────────────────────────────────────────────
    def test_read_receipt_broadcast(self):
        cid = self.open_conversation("admin", "expert", "Đọc chưa?")
        admin_ws, expert_ws = self.online("admin"), self.online("expert")
        expert_ws.send_json({"event": "conversation.read", "data": {"conversation_id": cid}})
        receipt = expect(admin_ws, "conversation.read", user_id=self.ids["expert"])
        self.assertIsNotNone(receipt["data"]["last_read_message_id"])
        expect(expert_ws, "conversation.read")  # đồng bộ badge các tab của người đọc
        self.assertEqual(
            self.rest("expert").get("/api/chat/unread-count").json()["data"]["unread_count"], 0
        )

    def test_idle_connection_closed(self):
        self.gateway.idle_timeout = 0.5
        ws = self.online("admin")
        expect_close(ws, 4408)

    # ── Đã nhận (delivery receipt) ──────────────────────────────────────────
    def test_online_recipient_marks_delivered_via_rest(self):
        admin_ws, expert_ws = self.online("admin"), self.online("expert")
        cid = self.open_conversation("admin", "expert", "Đã tới chưa?")
        message_id = expect(expert_ws, "message.new")["message_id"]
        receipt = expect(admin_ws, "conversation.delivered", user_id=self.ids["expert"])
        self.assertEqual(receipt["conversation_id"], cid)
        self.assertEqual(receipt["data"]["last_delivered_message_id"], message_id)

    def test_online_recipient_marks_delivered_via_websocket(self):
        cid = self.open_conversation("admin", "expert")
        admin_ws, expert_ws = self.online("admin"), self.online("expert")
        self.ws_send(expert_ws, cid, "Gửi qua WebSocket")
        ack = expect(expert_ws, "message.ack")
        receipt = expect(expert_ws, "conversation.delivered", user_id=self.ids["admin"])
        self.assertEqual(receipt["data"]["last_delivered_message_id"], ack["message_id"])
        expect(admin_ws, "message.new")

    def test_offline_recipient_delivered_when_reconnecting(self):
        admin_ws = self.online("admin")
        cid = self.open_conversation("admin", "expert", "Lúc bạn offline")
        expect_none(admin_ws, "conversation.delivered")  # người nhận chưa online
        detail = self.rest("admin").get(f"/api/chat/conversations/{cid}").json()["data"]
        self.assertIsNone(detail["peer_last_delivered_message_id"])

        self.online("expert")
        receipt = expect(admin_ws, "conversation.delivered", user_id=self.ids["expert"])
        self.assertEqual(receipt["data"]["last_delivered_message_id"], detail["last_message"]["id"])
        detail = self.rest("admin").get(f"/api/chat/conversations/{cid}").json()["data"]
        self.assertEqual(detail["peer_last_delivered_message_id"], detail["last_message"]["id"])

    def test_own_messages_do_not_create_delivery_receipts(self):
        self.open_conversation("admin", "expert", "Tin của tôi")
        expert_ws = self.online("expert")
        expect(expert_ws, "conversation.delivered", user_id=self.ids["expert"])  # expert nhận tin của admin
        admin_ws = self.online("admin")  # admin không có tin nào đang chờ
        expect_none(expert_ws, "conversation.delivered")
        expect_none(admin_ws, "conversation.delivered")


if __name__ == "__main__":
    unittest.main()
