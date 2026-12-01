"""Phát tin mới và ghi nhận trạng thái "Đã nhận" (delivery receipt).

- Tin được đẩy tới ít nhất một kết nối của người nhận → watermark
  last_delivered_message_id của họ tăng lên và người gửi nhận event
  conversation.delivered (giao diện hiển thị "Đã nhận").
- Người nhận đang offline → khi họ kết nối lại, deliver_pending() đánh dấu
  mọi tin đang chờ là đã nhận và báo cho người gửi.
- "Đã đọc" luôn kéo theo "Đã nhận" (xử lý trong ChatService.mark_read).
"""
import logging
from collections.abc import Callable

from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import SessionLocal
from app.realtime.chat_notifier import ChatNotifier, chat_notifier
from app.service.chat_service import ChatService, chat_service

logger = logging.getLogger(__name__)


class ChatDelivery:
    def __init__(self, notifier: ChatNotifier, service: ChatService, session_factory: Callable[[], Session]):
        self.notifier = notifier
        self.service = service
        self.session_factory = session_factory

    def _db_call(self, fn, *args):
        db = self.session_factory()
        try:
            return fn(db, *args)
        finally:
            db.close()

    async def broadcast_new_message(self, participant_ids, message: dict, exclude_connection_id: str | None = None) -> None:
        received = await self.notifier.message_created(participant_ids, message, exclude_connection_id)
        for user_id in received - {message["sender_id"]}:
            try:
                data = await run_in_threadpool(
                    self._db_call, self.service.mark_delivered, user_id, message["conversation_id"], message["id"]
                )
            except Exception:
                logger.exception("Không thể ghi nhận trạng thái đã nhận của tin nhắn.")
                continue
            if data:
                await self.notifier.conversation_delivered(participant_ids, data)

    async def deliver_pending(self, user_id: int) -> None:
        try:
            changes = await run_in_threadpool(self._db_call, self.service.mark_all_delivered, user_id)
        except Exception:
            logger.exception("Không thể cập nhật tin đã nhận khi người dùng kết nối lại.")
            return
        for change in changes:
            participant_ids = change.pop("participant_ids")
            await self.notifier.conversation_delivered(participant_ids, change)


chat_delivery = ChatDelivery(chat_notifier, chat_service, SessionLocal)
