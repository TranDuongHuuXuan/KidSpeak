from abc import ABC, abstractmethod
from typing import Any

from app.realtime.connection_manager import ConnectionManager, connection_manager


class ChatBroker(ABC):
    """Điểm phát event realtime duy nhất mà service/controller sử dụng.

    LocalBroker phát trực tiếp tới kết nối trong RAM (một instance backend).
    Khi triển khai nhiều instance, thay bằng RedisBroker: publish lên kênh
    Redis, mỗi instance subscribe rồi chuyển tiếp vào ConnectionManager của nó
    — không cần sửa ChatService hay controller.
    """

    @abstractmethod
    async def publish(
        self,
        user_ids,
        payload: dict[str, Any],
        exclude_connection_id: str | None = None,
    ) -> set[int]:
        """Trả về tập user đã nhận (dùng cho trạng thái "Đã nhận").
        Broker nhiều instance (Redis) không biết ngay kết quả → trả set() và để
        mỗi instance tự báo "đã nhận" cho kết nối của nó."""

    @abstractmethod
    async def publish_many(self, payloads_by_user: dict[int, dict[str, Any]]) -> None:
        """Gửi payload riêng cho từng user (dữ liệu phụ thuộc người xem)."""


class LocalBroker(ChatBroker):
    def __init__(self, manager: ConnectionManager):
        self.manager = manager

    async def publish(self, user_ids, payload, exclude_connection_id=None) -> set[int]:
        return await self.manager.send_to_users(user_ids, payload, exclude_connection_id)

    async def publish_many(self, payloads_by_user) -> None:
        for user_id, payload in payloads_by_user.items():
            await self.manager.send_to_users([user_id], payload)


chat_broker: ChatBroker = LocalBroker(connection_manager)
