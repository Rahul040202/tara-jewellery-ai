"""Chat API schemas."""

from typing import Annotated, Any

from pydantic import BaseModel, Field


class ChatContext(BaseModel):
    """What the page shows, sent back so follow-ups can refer to it."""

    # Products of the latest results, in the order shown
    shown_ids: list[Annotated[str, Field(max_length=200)]] = Field(default_factory=list, max_length=200)
    # Filters behind those results, as the "recommendations" event sent them
    filters: dict[str, Any] = Field(default_factory=dict)
    # The search text behind those results
    query: str | None = Field(default=None, max_length=1000)
    # The piece the customer opened or asked about last
    focus_id: str | None = Field(default=None, max_length=200)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    # Earlier customer messages in this conversation, oldest first. Filters such
    # as the category carry over to follow-ups that don't restate them.
    history: list[Annotated[str, Field(max_length=1000)]] = Field(default_factory=list, max_length=20)
    context: ChatContext | None = None
