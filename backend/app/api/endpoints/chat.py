"""Chat endpoint exposing recommendations as a server-sent event stream."""

import json
from collections.abc import AsyncIterator
import logging
from typing import Annotated

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from app.services.chat_service import chat_service

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    # Earlier customer messages in this conversation, oldest first. Filters such
    # as the category carry over to follow-ups that don't restate them.
    history: list[Annotated[str, Field(max_length=1000)]] = Field(
        default_factory=list, max_length=20
    )


async def _events(request: ChatRequest) -> AsyncIterator[str]:
    async for event in chat_service.respond(request.message, history=request.history):
        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("")
async def chat(request: ChatRequest) -> StreamingResponse:
    return StreamingResponse(
        _events(request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.websocket("/ws")
async def chat_websocket(websocket: WebSocket) -> None:
    """Stream chat events over WebSocket; send one JSON request per connection."""
    await websocket.accept()
    try:
        request = ChatRequest.model_validate(await websocket.receive_json())
        async for event in chat_service.respond(
            request.message, history=request.history
        ):
            await websocket.send_json(event)
    except ValidationError as error:
        await websocket.send_json(
            {
                "type": "error",
                "message": "Invalid chat request",
                "details": error.errors(),
            }
        )
        await websocket.close(code=1008)
    except WebSocketDisconnect:
        return
    except Exception:
        logger.exception("WebSocket chat failed")
        try:
            await websocket.send_json(
                {"type": "error", "message": "Chat processing failed"}
            )
            await websocket.close(code=1011)
        except WebSocketDisconnect:
            pass
