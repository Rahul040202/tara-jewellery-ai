"""Chat API schemas."""

from typing import Annotated

from pydantic import BaseModel, Field

from app.domain.chat_context import ChatContext


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    # Earlier customer messages in this conversation, oldest first. Filters such
    # as the category carry over to follow-ups that don't restate them.
    history: list[Annotated[str, Field(max_length=1000)]] = Field(default_factory=list, max_length=20)
    context: ChatContext | None = None
