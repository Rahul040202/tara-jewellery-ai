"""Chat endpoint exposing recommendations as a server-sent event stream."""

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.services.chat_service import chat_service

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)


async def _events(message: str) -> AsyncIterator[str]:
    async for event in chat_service.respond(message):
        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("")
async def chat(request: ChatRequest) -> StreamingResponse:
    return StreamingResponse(
        _events(request.message),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
