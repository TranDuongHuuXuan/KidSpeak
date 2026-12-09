"""WebSocket gateway cho chat realtime.

Vòng đời một kết nối:
1. Kiểm tra Origin (chống Cross-Site WebSocket Hijacking) → accept.
2. Client gửi frame đầu tiên {"event": "auth", "data": {"token": "<JWT>"}} trong
   AUTH_TIMEOUT giây (không đặt token trên URL để tránh lộ qua access log).
3. Xác thực JWT + tài khoản active (dùng chung resolve_current_user với REST).
4. Đăng ký kết nối, gửi "connected", báo online cho người có hội thoại chung.
5. Nhận event; mọi thao tác dữ liệu đi qua ChatService trong threadpool với
   session riêng, user được nạp lại từ DB ở mỗi event (bắt kịp khóa tài khoản/đổi role).
6. Tự đóng khi JWT hết hạn (4401), tài khoản bị khóa (4403) hoặc im lặng quá lâu (4408).
"""
import asyncio
import json
import logging
import time
from collections.abc import Callable
from typing import Any

from fastapi import HTTPException
from jose import jwt
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.websockets import WebSocket, WebSocketDisconnect

from app.core.rate_limiter import RateLimiter
from app.core.security import resolve_current_user
from app.realtime import events
from app.realtime.chat_delivery import ChatDelivery
from app.realtime.chat_notifier import ChatNotifier
from app.realtime.connection_manager import ChatConnection, ConnectionManager
from app.realtime.events import error_event, make_event
from app.schemas.chat_schema import (
    WsConversationSchema,
    WsPresenceQuerySchema,
    WsReadSchema,
    WsSendMessageSchema,
)
from app.service.chat_policy import ChatError, rate_limited, role_of
from app.service.chat_service import ChatService
from app.service.system_settings_service import system_settings_service
from app.utils.datetime_utils import iso, utcnow

logger = logging.getLogger(__name__)


class _AccountRevoked(Exception):
    """Tài khoản bị khóa/xóa trong lúc đang kết nối."""


class ChatGateway:
    def __init__(
        self,
        *,
        manager: ConnectionManager,
        notifier: ChatNotifier,
        service: ChatService,
        session_factory: Callable[[], Session],
        allowed_origins: Callable[[], list[str]],
        auth_timeout: float = 10.0,
        idle_timeout: float = 75.0,
        heartbeat_interval: float = 25.0,
        offline_grace: float = 3.0,
        typing_ttl: float = 6.0,
        membership_ttl: float = 60.0,
        max_frame_bytes: int = 32 * 1024,
        max_connections_per_user: int = 10,
        revalidate_interval: float = 60.0,
        frame_limiter: RateLimiter | None = None,
        typing_limiter: RateLimiter | None = None,
        presence_limiter: RateLimiter | None = None,
        delivery: ChatDelivery | None = None,
    ):
        self.manager = manager
        self.notifier = notifier
        self.service = service
        self.session_factory = session_factory
        self.delivery = delivery or ChatDelivery(notifier, service, session_factory)
        self.allowed_origins = allowed_origins
        self.auth_timeout = auth_timeout
        self.idle_timeout = idle_timeout
        self.heartbeat_interval = heartbeat_interval
        self.offline_grace = offline_grace
        self.typing_ttl = typing_ttl
        self.membership_ttl = membership_ttl
        self.max_frame_bytes = max_frame_bytes
        self.max_connections_per_user = max_connections_per_user
        self.revalidate_interval = revalidate_interval
        # Chống flood: mọi frame tính theo kết nối; typing/presence tính theo user.
        self.frame_limiter = frame_limiter or RateLimiter(60, 10)
        self.typing_limiter = typing_limiter or RateLimiter(20, 10)
        self.presence_limiter = presence_limiter or RateLimiter(10, 10)
        self._offline_tasks: dict[int, asyncio.Task] = {}
        self._typing_tasks: dict[tuple[int, int], asyncio.Task] = {}
        self._handlers = {
            events.PING: self._on_ping,
            events.MESSAGE_SEND: self._on_message_send,
            events.TYPING_START: self._on_typing_start,
            events.TYPING_STOP: self._on_typing_stop,
            events.CONVERSATION_READ: self._on_conversation_read,
            events.PRESENCE_QUERY: self._on_presence_query,
        }

    # ── Entry point ──────────────────────────────────────────────────────────
    async def handle(self, websocket: WebSocket) -> None:
        origin = websocket.headers.get("origin")
        if origin is not None and origin.rstrip("/") not in self.allowed_origins():
            await websocket.close(code=events.CLOSE_FORBIDDEN)
            return
        await websocket.accept()

        authenticated = await self._authenticate(websocket)
        if authenticated is None:
            return
        user, expires_at = authenticated

        blocked = await run_in_threadpool(self._chat_blocked, role_of(user))
        if blocked:
            await self._reject_unavailable(websocket, blocked)
            return

        if self.manager.connection_count(user.id) >= self.max_connections_per_user:
            await self._reject(websocket, events.CLOSE_RATE_LIMITED, "too_many_connections")
            return

        connection = ChatConnection(websocket, user.id)
        first_connection = self.manager.register(connection)
        offline_pending = self._cancel_offline(user.id)
        expiry_task = asyncio.create_task(self._close_when_expired(connection, expires_at))
        revalidate_task = asyncio.create_task(self._revalidate_periodically(connection, role_of(user)))
        try:
            peer_ids = await run_in_threadpool(self._db_call, self.service.peer_ids, user.id)
            await connection.send(make_event(events.CONNECTED, {
                "user": {"id": user.id, "full_name": user.full_name, "role": role_of(user)},
                "connection_id": connection.id,
                "online_user_ids": self.manager.online_among(peer_ids),
                "heartbeat_interval": self.heartbeat_interval,
                "server_time": iso(utcnow()),
            }))
            # Kết nối lại trong thời gian ân hạn → chưa từng báo offline, không báo online lại.
            if first_connection and not offline_pending:
                await self.notifier.presence_changed(peer_ids, user.id, online=True)
            # Tin người khác gửi lúc user offline → giờ đã tới thiết bị: báo "Đã nhận" cho người gửi.
            await self.delivery.deliver_pending(user.id)
            await self._receive_loop(connection)
        finally:
            expiry_task.cancel()
            revalidate_task.cancel()
            self.frame_limiter.forget(connection.id)
            await self._stop_typing_for(connection)
            if self.manager.unregister(connection):
                self._schedule_offline(user.id)

    # ── Authentication ───────────────────────────────────────────────────────
    async def _authenticate(self, websocket: WebSocket):
        try:
            frame = await self._receive_text(websocket, self.auth_timeout)
        except asyncio.TimeoutError:
            await self._reject(websocket, events.CLOSE_UNAUTHORIZED, "auth_timeout")
            return None
        except WebSocketDisconnect:
            return None

        token = None
        try:
            payload = json.loads(frame) if frame and len(frame) <= self.max_frame_bytes else None
            if isinstance(payload, dict) and payload.get("event") == events.AUTH:
                data = payload.get("data")
                token = data.get("token") if isinstance(data, dict) else None
        except ValueError:
            token = None
        if not isinstance(token, str) or not token.strip():
            await self._reject(websocket, events.CLOSE_UNAUTHORIZED, "auth_required")
            return None

        try:
            return await run_in_threadpool(self._resolve_user, token.strip())
        except HTTPException as error:
            code = events.CLOSE_FORBIDDEN if error.status_code == 403 else events.CLOSE_UNAUTHORIZED
            await self._reject(websocket, code, "account_disabled" if code == events.CLOSE_FORBIDDEN else "invalid_token")
            return None

    def _resolve_user(self, token: str):
        db = self.session_factory()
        try:
            user = resolve_current_user(token, db)  # kiểm tra chữ ký, exp, user tồn tại, active, role
            expires_at = float(jwt.get_unverified_claims(token)["exp"])
            db.expunge(user)
            return user, expires_at
        finally:
            db.close()

    @staticmethod
    async def _reject(websocket: WebSocket, code: int, reason: str) -> None:
        message = (
            "Bạn đang mở quá nhiều kết nối trò chuyện."
            if reason == "too_many_connections"
            else "Xác thực kết nối thất bại."
        )
        try:
            await websocket.send_json(error_event(reason.upper(), message))
            await websocket.close(code=code, reason=reason)
        except Exception:
            pass

    async def _close_when_expired(self, connection: ChatConnection, expires_at: float) -> None:
        await asyncio.sleep(max(0.0, expires_at - time.time()))
        await connection.send(error_event("TOKEN_EXPIRED", "Phiên đăng nhập đã hết hạn."))
        await connection.close(events.CLOSE_UNAUTHORIZED, "token_expired")

    async def _revalidate_periodically(self, connection: ChatConnection, initial_role: str | None) -> None:
        """Ngắt kết nối nếu tài khoản bị khóa/xóa hoặc đổi role (ví dụ được duyệt lên Expert)
        — kể cả khi user chỉ nghe mà không gửi event nào."""
        while not connection.closed:
            await asyncio.sleep(self.revalidate_interval)
            try:
                user = await run_in_threadpool(self._db_call, self.service.repository.get_user, connection.user_id)
            except Exception:
                logger.exception("Không thể kiểm tra lại tài khoản của kết nối chat.")
                continue
            if user is None or not user.is_active or user.role is None:
                await connection.send(error_event("ACCOUNT_DISABLED", "Tài khoản đã bị khóa."))
                await connection.close(events.CLOSE_FORBIDDEN, "account_disabled")
                return
            blocked = await run_in_threadpool(self._chat_blocked, initial_role)
            if blocked:
                await connection.send(error_event(blocked["code"], blocked["message"]))
                await connection.close(events.CLOSE_UNAVAILABLE, "chat_unavailable")
                return
            if role_of(user) != initial_role:
                await connection.send(error_event("ACCOUNT_CHANGED", "Quyền tài khoản đã thay đổi. Vui lòng đăng nhập lại."))
                await connection.close(events.CLOSE_UNAUTHORIZED, "account_changed")
                return

    # ── Receive loop ─────────────────────────────────────────────────────────
    @staticmethod
    async def _receive_text(websocket: WebSocket, timeout: float) -> str | None:
        message = await asyncio.wait_for(websocket.receive(), timeout)
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", 1000))
        return message.get("text")  # None nếu là frame nhị phân

    async def _receive_loop(self, connection: ChatConnection) -> None:
        while not connection.closed:
            try:
                frame = await self._receive_text(connection.websocket, self.idle_timeout)
            except asyncio.TimeoutError:
                await connection.close(events.CLOSE_IDLE_TIMEOUT, "idle_timeout")
                return
            except (WebSocketDisconnect, RuntimeError):
                return
            if connection.closed:
                return
            if self.frame_limiter.check(connection.id) is not None:
                await connection.send(error_event("RATE_LIMITED", "Kết nối gửi dữ liệu quá dồn dập."))
                await connection.close(events.CLOSE_RATE_LIMITED, "rate_limited")
                return
            if frame is not None and len(frame.encode("utf-8")) > self.max_frame_bytes:
                await connection.send(error_event("FRAME_TOO_LARGE", "Dữ liệu gửi lên quá lớn."))
                await connection.close(events.CLOSE_MESSAGE_TOO_BIG, "frame_too_large")
                return
            await self._dispatch(connection, frame)

    async def _dispatch(self, connection: ChatConnection, frame: str | None) -> None:
        try:
            payload = json.loads(frame) if frame is not None else None
        except ValueError:
            payload = None
        if not isinstance(payload, dict) or not isinstance(payload.get("event"), str):
            await connection.send(error_event("INVALID_FRAME", "Định dạng sự kiện không hợp lệ."))
            return
        request_id = payload.get("request_id")
        if not isinstance(request_id, str) or len(request_id) > 64:
            request_id = None
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}

        handler = self._handlers.get(payload["event"])
        if handler is None:
            await connection.send(error_event("UNKNOWN_EVENT", "Sự kiện không được hỗ trợ.", request_id))
            return
        try:
            await handler(connection, data, request_id)
        except ChatError as error:
            await connection.send(error_event(error.code, str(error), request_id, error.retry_after))
        except ValidationError:
            await connection.send(error_event("VALIDATION_ERROR", "Dữ liệu sự kiện không hợp lệ.", request_id))
        except _AccountRevoked:
            await connection.send(error_event("ACCOUNT_DISABLED", "Tài khoản đã bị khóa.", request_id))
            await connection.close(events.CLOSE_FORBIDDEN, "account_disabled")
        except Exception:
            logger.exception("Lỗi xử lý sự kiện WebSocket chat.")
            await connection.send(error_event("INTERNAL_ERROR", "Máy chủ gặp lỗi khi xử lý sự kiện.", request_id))

    # ── DB helpers (chạy trong threadpool) ───────────────────────────────────
    def _chat_blocked(self, role: str | None) -> dict | None:
        """Admin tắt / bảo trì Tin nhắn hoặc bảo trì toàn hệ thống (Admin luôn được dùng)."""
        try:
            config = system_settings_service.get_cached_config(self.session_factory)
        except Exception:  # noqa: BLE001
            return None
        return system_settings_service.check_access(config, role, "/chat", "GET")

    @staticmethod
    async def _reject_unavailable(websocket: WebSocket, blocked: dict) -> None:
        try:
            await websocket.send_json(error_event(blocked["code"], blocked["message"]))
            await websocket.close(code=events.CLOSE_UNAVAILABLE, reason="chat_unavailable")
        except Exception:  # noqa: BLE001
            pass

    def _db_call(self, fn, *args):
        db = self.session_factory()
        try:
            return fn(db, *args)
        finally:
            db.close()

    def _as_user(self, user_id: int, fn):
        """Nạp lại user từ DB rồi chạy fn(db, user) — bắt kịp khóa tài khoản/đổi role."""
        db = self.session_factory()
        try:
            user = self.service.repository.get_user(db, user_id)
            if user is None or not user.is_active or user.role is None:
                raise _AccountRevoked()
            return fn(db, user)
        finally:
            db.close()

    async def _run(self, connection: ChatConnection, fn):
        return await run_in_threadpool(self._as_user, connection.user_id, fn)

    async def _participants(self, connection: ChatConnection, conversation_id: int) -> list[int]:
        """Danh sách thành viên (đã kiểm tra quyền), cache ngắn hạn cho typing."""
        cached = connection.membership.get(conversation_id)
        now = time.monotonic()
        if cached and cached[0] > now:
            return cached[1]

        def load(db, user):
            self.service.ensure_participant(db, user.id, conversation_id)
            return self.service.participant_ids(db, conversation_id)

        participant_ids = await self._run(connection, load)
        connection.membership[conversation_id] = (now + self.membership_ttl, participant_ids)
        return participant_ids

    # ── Handlers ─────────────────────────────────────────────────────────────
    async def _on_ping(self, connection: ChatConnection, _data: dict, request_id: str | None) -> None:
        await connection.send(make_event(events.PONG, request_id=request_id))

    async def _on_message_send(self, connection: ChatConnection, data: dict, request_id: str | None) -> None:
        payload = WsSendMessageSchema.model_validate(data)

        def send(db, user):
            message, created = self.service.send_text_message(
                db, user, payload.conversation_id, payload.content,
                payload.client_message_id, payload.reply_to_message_id,
            )
            participant_ids = self.service.participant_ids(db, payload.conversation_id) if created else []
            return message, created, participant_ids

        message, created, participant_ids = await self._run(connection, send)
        await connection.send(make_event(
            events.MESSAGE_ACK,
            {"message": message, "created": created},
            conversation_id=payload.conversation_id,
            message_id=message["id"],
            request_id=request_id,
        ))
        if created:
            await self.delivery.broadcast_new_message(participant_ids, message, exclude_connection_id=connection.id)
        await self._stop_typing(connection.user_id, payload.conversation_id)

    async def _on_typing_start(self, connection: ChatConnection, data: dict, _request_id: str | None) -> None:
        conversation_id = WsConversationSchema.model_validate(data).conversation_id
        if self.typing_limiter.check(str(connection.user_id)) is not None:
            return  # typing chỉ là tín hiệu phụ: bỏ qua lặng lẽ khi vượt ngưỡng
        participant_ids = await self._participants(connection, conversation_id)
        key = (connection.user_id, conversation_id)
        previous = self._typing_tasks.pop(key, None)
        if previous is not None:
            previous.cancel()
        else:
            recipients = [uid for uid in participant_ids if uid != connection.user_id]
            await self.notifier.typing(events.TYPING_START, recipients, conversation_id, connection.user_id)
        self._typing_tasks[key] = asyncio.create_task(self._typing_timeout(key, participant_ids))

    async def _on_typing_stop(self, connection: ChatConnection, data: dict, _request_id: str | None) -> None:
        conversation_id = WsConversationSchema.model_validate(data).conversation_id
        await self._stop_typing(connection.user_id, conversation_id)

    async def _on_conversation_read(self, connection: ChatConnection, data: dict, request_id: str | None) -> None:
        payload = WsReadSchema.model_validate(data)

        def mark(db, user):
            result = self.service.mark_read(db, user, payload.conversation_id, payload.last_message_id)
            participant_ids = self.service.participant_ids(db, payload.conversation_id) if result["changed"] else []
            return result, participant_ids

        result, participant_ids = await self._run(connection, mark)
        if result["changed"]:
            await self.notifier.conversation_read(participant_ids, result)
        else:
            await connection.send(make_event(
                events.CONVERSATION_READ, result,
                conversation_id=payload.conversation_id, request_id=request_id,
            ))

    async def _on_presence_query(self, connection: ChatConnection, data: dict, request_id: str | None) -> None:
        requested = set(WsPresenceQuerySchema.model_validate(data).user_ids)
        retry_after = self.presence_limiter.check(str(connection.user_id))
        if retry_after is not None:
            raise rate_limited(retry_after)
        allowed = set(await self._run(connection, lambda db, user: self.service.peer_ids(db, user.id)))
        users = [
            {"user_id": user_id, "online": self.manager.is_online(user_id)}
            for user_id in sorted(requested & allowed)
        ]
        await connection.send(make_event(events.USER_PRESENCE, {"users": users}, request_id=request_id))

    # ── Typing helpers ───────────────────────────────────────────────────────
    async def _typing_timeout(self, key: tuple[int, int], participant_ids: list[int]) -> None:
        await asyncio.sleep(self.typing_ttl)
        if self._typing_tasks.get(key) is asyncio.current_task():
            self._typing_tasks.pop(key, None)
            user_id, conversation_id = key
            recipients = [uid for uid in participant_ids if uid != user_id]
            await self.notifier.typing(events.TYPING_STOP, recipients, conversation_id, user_id)

    async def _stop_typing(self, user_id: int, conversation_id: int) -> None:
        task = self._typing_tasks.pop((user_id, conversation_id), None)
        if task is None:
            return
        task.cancel()
        recipients = [
            uid for uid in self._cached_participants(user_id, conversation_id) if uid != user_id
        ]
        await self.notifier.typing(events.TYPING_STOP, recipients, conversation_id, user_id)

    def _cached_participants(self, user_id: int, conversation_id: int) -> list[int]:
        for connection in self.manager.connections_of(user_id):
            cached = connection.membership.get(conversation_id)
            if cached:
                return cached[1]
        return []

    async def _stop_typing_for(self, connection: ChatConnection) -> None:
        # Gửi typing.stop trước khi gỡ kết nối, để còn tra được danh sách thành viên đã cache.
        if self.manager.connection_count(connection.user_id) > 1:
            return  # tab khác của user vẫn có thể đang gõ
        for user_id, conversation_id in list(self._typing_tasks):
            if user_id == connection.user_id:
                await self._stop_typing(user_id, conversation_id)

    # ── Presence helpers ─────────────────────────────────────────────────────
    def _cancel_offline(self, user_id: int) -> bool:
        task = self._offline_tasks.pop(user_id, None)
        if task is None or task.done():
            return False
        task.cancel()
        return True

    def _schedule_offline(self, user_id: int) -> None:
        self._offline_tasks[user_id] = asyncio.create_task(self._announce_offline(user_id))

    async def _announce_offline(self, user_id: int) -> None:
        await asyncio.sleep(self.offline_grace)
        if self._offline_tasks.get(user_id) is not asyncio.current_task():
            return
        self._offline_tasks.pop(user_id, None)
        if self.manager.is_online(user_id):
            return
        try:
            peer_ids = await run_in_threadpool(self._db_call, self.service.peer_ids, user_id)
            await self.notifier.presence_changed(peer_ids, user_id, online=False)
        except Exception:
            logger.exception("Không thể phát trạng thái offline.")
