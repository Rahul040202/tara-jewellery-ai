"""Chat response service and SSE event preparation."""

from collections.abc import AsyncIterator
from typing import Any

from app.agents.sales_agent import recommend


class ChatService:
    async def respond(self, message: str) -> AsyncIterator[dict[str, Any]]:
        result = await recommend(message)
        yield {"type": "recommendations", **result}
        yield {"type": "done"}


chat_service = ChatService()
