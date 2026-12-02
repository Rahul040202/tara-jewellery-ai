"""Chat response service and SSE event preparation."""

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

from app.agents.intent_extraction_agent import (
    conversation_intent,
    extract_query_intent,
    extract_rule_intent,
)
from app.agents.sales_agent import stream_recommendation_reply
from app.schemas.query_intent import QueryIntent
from app.services.catalog_overview import is_catalog_overview_request, overview_reply
from app.services.search_service import search_service
from app.services.small_talk import small_talk_reply

logger = logging.getLogger(__name__)

_HISTORY_FOR_CONTEXT = 6


async def _extract_intent(message: str) -> QueryIntent | None:
    try:
        return await extract_query_intent(message)
    except Exception:
        logger.exception("Intent extraction failed; using unfiltered semantic search")
        return None


class ChatService:
    async def respond(
        self,
        message: str,
        history: list[str] | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        canned = small_talk_reply(message)
        if canned is not None:
            yield {"type": "token", "content": canned}
            yield {"type": "done"}
            return

        history = [text for text in (history or []) if text.strip()][-_HISTORY_FOR_CONTEXT:]
        yield {"type": "status", "message": "Finding matching products"}

        if (
            is_catalog_overview_request(message)
            and extract_rule_intent(message).to_chroma_where() is None
        ):
            # Answered from catalog stats, no model call.
            overview = await search_service.catalog_overview()
            samples = [product for group in overview for product in group["samples"]]
            yield {
                "type": "recommendations",
                "products": [product.model_dump(mode="json") for product in samples],
                "filters": {},
            }
            yield {"type": "token", "content": overview_reply(overview)}
            yield {"type": "done"}
            return

        # Embed and look up named products while intent extraction runs.
        intent_task = asyncio.create_task(_extract_intent(message))
        try:
            embedding, named_products = await asyncio.gather(
                search_service.embed_query(message),
                search_service.find_named_products(message),
            )
            if named_products:
                # Asked by name: no inferred filters needed.
                intent_task.cancel()
                intent = None
            else:
                intent = await intent_task
        finally:
            if not intent_task.done():
                intent_task.cancel()

        if intent is not None or not named_products:
            # Follow-ups inherit earlier filters unless the new message overrides them.
            intent = (intent or QueryIntent()).filled_from(conversation_intent(history))
            if intent.to_chroma_where() is None:
                intent = None

        products = await search_service.search_products(
            message,
            limit=10,
            intent=intent,
            embedding=embedding,
            named_products=named_products,
        )
        product_data = [product.model_dump(mode="json") for product in products]
        # Cards first; the reply streams in after them.
        yield {
            "type": "recommendations",
            "products": product_data,
            "filters": intent.model_dump(exclude_none=True) if intent else {},
        }
        yield {"type": "status", "message": "Writing response"}
        async for content in stream_recommendation_reply(
            message,
            product_data,
            named_count=len(named_products),
            history=history,
        ):
            yield {"type": "token", "content": content}
        yield {"type": "done"}


chat_service = ChatService()
