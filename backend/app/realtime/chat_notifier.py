from typing import Any

from app.realtime import events
from app.realtime.broker import ChatBroker, chat_broker
from app.realtime.events import make_event


class ChatNotifier:
    """Dựng event chat và phát qua broker. Dùng chung cho REST và WebSocket.

    Chỉ gọi SAU khi dữ liệu đã commit vào PostgreSQL — người nhận offline sẽ
    lấy lại tin qua REST khi kết nối lại.
    """

    def __init__(self, broker: ChatBroker):
        self.broker = broker

    async def message_created(self, participant_ids, message: dict[str, Any], exclude_connection_id=None) -> set[int]:
        """Phát message.new; trả về tập user đã nhận được (để ghi nhận "Đã nhận")."""
        return await self.broker.publish(
            participant_ids,
            make_event(
                events.MESSAGE_NEW,
                {"message": message},
                conversation_id=message["conversation_id"],
                message_id=message["id"],
            ),
            exclude_connection_id,
        )

    async def message_recalled(self, participant_ids, message: dict[str, Any]) -> None:
        await self.broker.publish(
            participant_ids,
            make_event(
                events.MESSAGE_RECALLED,
                {"message": message},
                conversation_id=message["conversation_id"],
                message_id=message["id"],
            ),
        )

    async def message_deleted(self, user_id: int, data: dict[str, Any]) -> None:
        """"Xóa ở phía tôi" chỉ đồng bộ tới các tab khác của chính người xóa."""
        await self.broker.publish(
            [user_id],
            make_event(
                events.MESSAGE_DELETED,
                data,
                conversation_id=data["conversation_id"],
                message_id=data["message_id"],
            ),
        )

    async def conversation_read(self, participant_ids, data: dict[str, Any]) -> None:
        await self.broker.publish(
            participant_ids,
            make_event(events.CONVERSATION_READ, data, conversation_id=data["conversation_id"]),
        )

    async def conversation_delivered(self, participant_ids, data: dict[str, Any]) -> None:
        await self.broker.publish(
            participant_ids,
            make_event(events.CONVERSATION_DELIVERED, data, conversation_id=data["conversation_id"]),
        )

    async def conversation_changed(self, event: str, views: dict[int, dict[str, Any]]) -> None:
        await self.broker.publish_many({
            user_id: make_event(event, {"conversation": view}, conversation_id=view["id"])
            for user_id, view in views.items()
        })

    async def typing(self, event: str, recipient_ids, conversation_id: int, user_id: int) -> None:
        await self.broker.publish(
            recipient_ids,
            make_event(event, {"user_id": user_id}, conversation_id=conversation_id),
        )

    async def presence_changed(self, peer_ids, user_id: int, online: bool) -> None:
        await self.broker.publish(
            peer_ids,
            make_event(events.USER_ONLINE if online else events.USER_OFFLINE, {"user_id": user_id}),
        )


chat_notifier = ChatNotifier(chat_broker)
