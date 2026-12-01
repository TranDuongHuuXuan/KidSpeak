from fastapi import APIRouter, WebSocket

from app.config.config import settings
from app.core.database import SessionLocal
from app.realtime.chat_gateway import ChatGateway
from app.realtime.chat_delivery import chat_delivery
from app.realtime.chat_notifier import chat_notifier
from app.realtime.connection_manager import connection_manager
from app.service.chat_service import chat_service

chat_ws_router = APIRouter(tags=["Chat realtime"])

chat_gateway = ChatGateway(
    manager=connection_manager,
    notifier=chat_notifier,
    service=chat_service,
    session_factory=SessionLocal,
    allowed_origins=lambda: [origin.rstrip("/") for origin in settings.cors_origins],
    delivery=chat_delivery,
)


@chat_ws_router.websocket("/ws/chat")
async def chat_socket(websocket: WebSocket):
    """Kết nối realtime. Gửi {"event": "auth", "data": {"token": "<JWT>"}} ngay sau khi mở."""
    await chat_gateway.handle(websocket)
