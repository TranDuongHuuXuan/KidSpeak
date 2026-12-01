from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.text import strip_control_chars

MAX_MESSAGE_LENGTH = 5000
CLIENT_MESSAGE_ID_PATTERN = r"^[A-Za-z0-9-]{8,36}$"


def _clean_text(value: str | None, *, required: bool) -> str | None:
    if value is None:
        if required:
            raise ValueError("Tin nhắn không được để trống.")
        return None
    value = strip_control_chars(value).strip()
    if not value:
        if required:
            raise ValueError("Tin nhắn không được để trống.")
        return None
    return value


class CreateConversationSchema(BaseModel):
    recipient_id: int = Field(gt=0)
    initial_message: str | None = Field(default=None, max_length=MAX_MESSAGE_LENGTH)
    client_message_id: str | None = Field(default=None, pattern=CLIENT_MESSAGE_ID_PATTERN)

    model_config = ConfigDict(extra="forbid")

    @field_validator("initial_message")
    @classmethod
    def clean_initial_message(cls, value: str | None) -> str | None:
        return _clean_text(value, required=False)


class SendMessageSchema(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    client_message_id: str | None = Field(default=None, pattern=CLIENT_MESSAGE_ID_PATTERN)
    reply_to_message_id: int | None = Field(default=None, gt=0)

    model_config = ConfigDict(extra="forbid")

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        return _clean_text(value, required=True)


class AttachmentFormSchema(BaseModel):
    """Các field text đi kèm file trong multipart form."""

    caption: str | None = Field(default=None, max_length=MAX_MESSAGE_LENGTH)
    client_message_id: str | None = Field(default=None, pattern=CLIENT_MESSAGE_ID_PATTERN)
    reply_to_message_id: int | None = Field(default=None, gt=0)

    model_config = ConfigDict(extra="forbid")

    @field_validator("caption")
    @classmethod
    def clean_caption(cls, value: str | None) -> str | None:
        return _clean_text(value, required=False)


class MarkReadSchema(BaseModel):
    last_message_id: int | None = Field(default=None, gt=0)

    model_config = ConfigDict(extra="forbid")


class UpdateConversationSchema(BaseModel):
    is_active: bool

    model_config = ConfigDict(extra="forbid")


# ── Payload WebSocket (client → server) ─────────────────────────────────────
class WsSendMessageSchema(SendMessageSchema):
    conversation_id: int = Field(gt=0)


class WsConversationSchema(BaseModel):
    conversation_id: int = Field(gt=0)

    model_config = ConfigDict(extra="forbid")


class WsReadSchema(WsConversationSchema):
    last_message_id: int | None = Field(default=None, gt=0)


class WsPresenceQuerySchema(BaseModel):
    user_ids: list[int] = Field(default_factory=list, max_length=200)

    model_config = ConfigDict(extra="forbid")
