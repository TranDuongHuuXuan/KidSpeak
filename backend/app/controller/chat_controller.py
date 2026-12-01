import math

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException

from app.core.database import get_db
from app.core.logger import logger
from app.core.security import get_current_user
from app.models.user import User
from app.realtime import events
from app.realtime.chat_delivery import chat_delivery
from app.realtime.chat_notifier import chat_notifier
from app.schemas.base_schema import DataResponse
from app.schemas.chat_schema import (
    AttachmentFormSchema,
    CreateConversationSchema,
    MarkReadSchema,
    SendMessageSchema,
    UpdateConversationSchema,
)
from app.service.chat_attachment import MAX_ATTACHMENT_BYTES
from app.service.chat_policy import ChatError
from app.service.chat_service import chat_service

chat_router = APIRouter(prefix="/chat", tags=["Chat"])


def _fail(error: ChatError):
    detail = {"code": error.code, "message": str(error)}
    headers = None
    if error.retry_after is not None:
        detail["retry_after"] = error.retry_after
        headers = {"Retry-After": str(max(1, math.ceil(error.retry_after)))}
    raise HTTPException(status_code=error.status_code, detail=detail, headers=headers)


def _delete_objects(object_keys: list[str]) -> None:
    if not object_keys:
        return
    result = chat_service.storage.delete_many(object_keys)
    if result["failed"]:
        logger.error(f"Không xóa được {len(result['failed'])} file đính kèm của tin nhắn đã thu hồi.")


@chat_router.get("/contacts")
def list_contacts(
    role: str | None = Query(None, max_length=20),
    search: str | None = Query(None, max_length=120),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return DataResponse(data=chat_service.list_contacts(db, current_user, role, search, page, page_size))
    except ChatError as error:
        _fail(error)


@chat_router.get("/conversations")
def list_conversations(
    search: str | None = Query(None, max_length=120),
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return DataResponse(data=chat_service.list_conversations(db, current_user, search, page, page_size))


@chat_router.post("/conversations")
def create_conversation(
    data: CreateConversationSchema,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = chat_service.create_conversation(
            db, current_user, data.recipient_id, data.initial_message, data.client_message_id
        )
        conversation_id = result["conversation"]["id"]
        if result["created"] or result["message"]:
            # Người nhận chỉ thấy hội thoại khi đã có tin nhắn; tab khác của người tạo luôn thấy.
            views = chat_service.conversation_views(db, conversation_id)
            if not result["message"]:
                views = {current_user.id: views[current_user.id]} if current_user.id in views else {}
            event = events.CONVERSATION_CREATED if result["created"] else events.CONVERSATION_UPDATED
            background_tasks.add_task(chat_notifier.conversation_changed, event, views)
        if result["message"]:
            background_tasks.add_task(
                chat_delivery.broadcast_new_message,
                chat_service.participant_ids(db, conversation_id),
                result["message"],
            )
        if result["created"]:
            return DataResponse(data=result, code="201", message="Đã tạo cuộc trò chuyện.")
        return DataResponse(data=result)
    except ChatError as error:
        _fail(error)


@chat_router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return DataResponse(data=chat_service.get_conversation(db, current_user, conversation_id))
    except ChatError as error:
        _fail(error)


@chat_router.patch("/conversations/{conversation_id}")
def update_conversation(
    conversation_id: int,
    data: UpdateConversationSchema,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        conversation = chat_service.set_conversation_active(db, current_user, conversation_id, data.is_active)
        background_tasks.add_task(
            chat_notifier.conversation_changed,
            events.CONVERSATION_UPDATED,
            chat_service.conversation_views(db, conversation_id),
        )
        return DataResponse(data=conversation, message="Đã cập nhật cuộc trò chuyện.")
    except ChatError as error:
        _fail(error)


@chat_router.get("/conversations/{conversation_id}/messages")
def list_messages(
    conversation_id: int,
    before_id: int | None = Query(None, ge=1),
    after_id: int | None = Query(None, ge=0),
    limit: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return DataResponse(
            data=chat_service.list_messages(db, current_user, conversation_id, before_id, after_id, limit)
        )
    except ChatError as error:
        _fail(error)


@chat_router.post("/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: int,
    data: SendMessageSchema,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        message, created = chat_service.send_text_message(
            db,
            current_user,
            conversation_id,
            data.content,
            data.client_message_id,
            data.reply_to_message_id,
        )
        if created:
            background_tasks.add_task(
                chat_delivery.broadcast_new_message,
                chat_service.participant_ids(db, conversation_id),
                message,
            )
            return DataResponse(data=message, code="201", message="Đã gửi tin nhắn.")
        return DataResponse(data=message, message="Tin nhắn đã được gửi trước đó.")
    except ChatError as error:
        _fail(error)


_MULTIPART_OVERHEAD = 64 * 1024
_ATTACHMENT_OPENAPI = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {"type": "string", "format": "binary"},
                        "caption": {"type": "string", "maxLength": 5000},
                        "client_message_id": {"type": "string"},
                        "reply_to_message_id": {"type": "integer"},
                    },
                }
            }
        },
    }
}


async def _read_attachment_form(request: Request) -> tuple[str | None, str | None, bytes, AttachmentFormSchema]:
    """Đọc multipart có giới hạn: chặn theo Content-Length TRƯỚC khi nhận body,
    chỉ 1 file + tối đa 3 field text, và đọc file tối đa MAX_ATTACHMENT_BYTES + 1 byte."""
    length = request.headers.get("content-length")
    if not length or not length.isdecimal():
        raise HTTPException(status.HTTP_411_LENGTH_REQUIRED, {"code": "LENGTH_REQUIRED", "message": "Thiếu Content-Length."})
    if int(length) > MAX_ATTACHMENT_BYTES + _MULTIPART_OVERHEAD:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            {"code": "FILE_TOO_LARGE", "message": "File vượt quá dung lượng cho phép."},
        )
    try:
        form = await request.form(max_files=1, max_fields=3, max_part_size=32 * 1024)
    except (MultiPartException, ValueError, KeyError) as error:
        raise HTTPException(400, {"code": "INVALID_FORM", "message": "Dữ liệu gửi lên không hợp lệ."}) from error
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(400, {"code": "FILE_REQUIRED", "message": "Vui lòng chọn file để gửi."})
        fields = {
            name: value
            for name, value in form.multi_items()
            if name != "file" and isinstance(value, str) and value != ""
        }
        try:
            meta = AttachmentFormSchema.model_validate(fields)
        except ValidationError as error:
            raise HTTPException(422, {"code": "VALIDATION_ERROR", "message": "Thông tin kèm file không hợp lệ."}) from error
        data = await upload.read(MAX_ATTACHMENT_BYTES + 1)
        return upload.filename, upload.content_type, data, meta
    finally:
        await form.close()


@chat_router.post("/conversations/{conversation_id}/attachments", openapi_extra=_ATTACHMENT_OPENAPI)
async def send_attachment(
    conversation_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Gửi ảnh / audio / PDF / DOCX (multipart: file, caption?, client_message_id?, reply_to_message_id?)."""
    filename, content_type, data, meta = await _read_attachment_form(request)
    try:
        message, created = await run_in_threadpool(
            lambda: chat_service.send_attachment_message(
                db, current_user, conversation_id,
                filename=filename,
                declared_type=content_type,
                data=data,
                caption=meta.caption,
                client_message_id=meta.client_message_id,
                reply_to_message_id=meta.reply_to_message_id,
            )
        )
        if created:
            participant_ids = await run_in_threadpool(chat_service.participant_ids, db, conversation_id)
            background_tasks.add_task(chat_delivery.broadcast_new_message, participant_ids, message)
            return DataResponse(data=message, code="201", message="Đã gửi file.")
        return DataResponse(data=message, message="Tin nhắn đã được gửi trước đó.")
    except ChatError as error:
        _fail(error)


@chat_router.get("/attachments/{attachment_id}/url")
def get_attachment_url(
    attachment_id: int,
    download: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Link tải ngắn hạn (presigned) — chỉ thành viên hội thoại mới lấy được."""
    try:
        return DataResponse(data=chat_service.get_attachment_url(db, current_user, attachment_id, download))
    except ChatError as error:
        _fail(error)


@chat_router.get("/conversations/{conversation_id}/messages/search")
def search_messages(
    conversation_id: int,
    q: str = Query(..., min_length=2, max_length=100),
    limit: int = Query(20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return DataResponse(data=chat_service.search_messages(db, current_user, conversation_id, q, limit))
    except ChatError as error:
        _fail(error)


@chat_router.post("/conversations/{conversation_id}/read")
def mark_read(
    conversation_id: int,
    background_tasks: BackgroundTasks,
    data: MarkReadSchema | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        last_message_id = data.last_message_id if data else None
        result = chat_service.mark_read(db, current_user, conversation_id, last_message_id)
        if result["changed"]:
            background_tasks.add_task(
                chat_notifier.conversation_read,
                chat_service.participant_ids(db, conversation_id),
                result,
            )
        return DataResponse(data=result)
    except ChatError as error:
        _fail(error)


@chat_router.post("/messages/{message_id}/recall")
def recall_message(
    message_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        message, object_keys = chat_service.recall_message(db, current_user, message_id)
    except ChatError as error:
        _fail(error)
    background_tasks.add_task(
        chat_notifier.message_recalled,
        chat_service.participant_ids(db, message["conversation_id"]),
        message,
    )
    background_tasks.add_task(_delete_objects, object_keys)
    return DataResponse(data=message, message="Đã thu hồi tin nhắn.")


@chat_router.delete("/messages/{message_id}", status_code=status.HTTP_200_OK)
def hide_message(
    message_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = chat_service.hide_message(db, current_user, message_id)
        background_tasks.add_task(chat_notifier.message_deleted, current_user.id, result)
        return DataResponse(data=result, message="Đã xóa tin nhắn.")
    except ChatError as error:
        _fail(error)


@chat_router.get("/unread-count")
def unread_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return DataResponse(data={"unread_count": chat_service.unread_total(db, current_user)})
