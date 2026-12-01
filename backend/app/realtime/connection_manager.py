import asyncio
import logging
from typing import Any
from uuid import uuid4

from starlette.websockets import WebSocket

logger = logging.getLogger(__name__)


class ChatConnection:
    """Một WebSocket đã xác thực (một tab/thiết bị của người dùng)."""

    def __init__(self, websocket: WebSocket, user_id: int):
        self.id = uuid4().hex
        self.websocket = websocket
        self.user_id = user_id
        self._send_lock = asyncio.Lock()
        self.closed = False
        # conversation_id → (thời điểm hết hạn cache, [participant user ids]) — dùng cho typing.
        self.membership: dict[int, tuple[float, list[int]]] = {}

    async def send(self, payload: dict[str, Any]) -> bool:
        if self.closed:
            return False
        try:
            async with self._send_lock:
                await self.websocket.send_json(payload)
            return True
        except Exception:
            # Socket đã đóng phía client; vòng nhận sẽ tự dọn kết nối.
            self.closed = True
            return False

    async def close(self, code: int, reason: str = "") -> None:
        if self.closed:
            return
        self.closed = True
        try:
            await self.websocket.close(code=code, reason=reason)
        except Exception:
            logger.debug("WebSocket đã đóng trước khi gửi close frame.")


class ConnectionManager:
    """Theo dõi kết nối đang hoạt động trong RAM của MỘT instance backend.

    Một user có thể có nhiều kết nối (nhiều tab/thiết bị); user chỉ offline khi
    không còn kết nối nào. Khi chạy nhiều instance, việc phát event giữa các
    instance đi qua ChatBroker (ví dụ Redis Pub/Sub), không qua lớp này.
    """

    def __init__(self) -> None:
        self._connections: dict[int, dict[str, ChatConnection]] = {}

    def register(self, connection: ChatConnection) -> bool:
        """Thêm kết nối; trả True nếu đây là kết nối đầu tiên của user (vừa online)."""
        user_connections = self._connections.setdefault(connection.user_id, {})
        first = not user_connections
        user_connections[connection.id] = connection
        return first

    def unregister(self, connection: ChatConnection) -> bool:
        """Gỡ kết nối; trả True nếu user không còn kết nối nào."""
        user_connections = self._connections.get(connection.user_id)
        if not user_connections:
            return False
        user_connections.pop(connection.id, None)
        if user_connections:
            return False
        self._connections.pop(connection.user_id, None)
        return True

    def is_online(self, user_id: int) -> bool:
        return bool(self._connections.get(user_id))

    def online_among(self, user_ids) -> list[int]:
        return [user_id for user_id in user_ids if self.is_online(user_id)]

    def connection_count(self, user_id: int) -> int:
        return len(self._connections.get(user_id, {}))

    def connections_of(self, user_id: int) -> list[ChatConnection]:
        return list(self._connections.get(user_id, {}).values())

    async def disconnect_user(
        self,
        user_id: int,
        code: int,
        reason: str,
        payload: dict[str, Any] | None = None,
    ) -> int:
        """Đóng mọi kết nối của user (ví dụ khi Admin khóa tài khoản)."""
        connections = self.connections_of(user_id)
        for connection in connections:
            if payload is not None:
                await connection.send(payload)
            await connection.close(code, reason)
        return len(connections)

    async def send_to_users(
        self,
        user_ids,
        payload: dict[str, Any],
        exclude_connection_id: str | None = None,
    ) -> set[int]:
        """Gửi tới mọi kết nối của các user; trả về tập user nhận được qua ít nhất một kết nối."""
        targets = [
            connection
            for user_id in set(user_ids)
            for connection in list(self._connections.get(user_id, {}).values())
            if connection.id != exclude_connection_id
        ]
        if not targets:
            return set()
        results = await asyncio.gather(*(connection.send(payload) for connection in targets))
        return {connection.user_id for connection, delivered in zip(targets, results) if delivered}


connection_manager = ConnectionManager()
