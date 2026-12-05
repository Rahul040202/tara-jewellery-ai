"""Chat endpoint exposing recommendations as a server-sent event stream."""

import json
from collections.abc import AsyncIterator
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from app.api.deps import Chat
from app.schemas.chat import ChatRequest
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


async def _events(chat: ChatService, request: ChatRequest) -> AsyncIterator[str]:
    try:
        async for event in chat.respond(request.message, history=request.history, context=request.context):
            yield _sse(event)
    except Exception:
        logger.exception("Chat failed")
        yield _sse({"type": "error", "message": "Something went wrong on our side. Please try again."})


@router.post("")
async def chat_stream(chat: Chat, request: ChatRequest) -> StreamingResponse:
    return StreamingResponse(
        _events(chat, request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.websocket("/ws")
async def chat_websocket(websocket: WebSocket, chat: Chat) -> None:
    """Stream chat events over WebSocket; send one JSON request per connection."""
    await websocket.accept()
    try:
        request = ChatRequest.model_validate(await websocket.receive_json())
        async for event in chat.respond(
            request.message, history=request.history, context=request.context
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
