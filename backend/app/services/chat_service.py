"""Chat response service and SSE event preparation."""

from collections.abc import AsyncIterator
import logging
from typing import Any

from app.agents.sales_agent import stream_recommendation_reply
from app.agents.intent_extraction_agent import extract_query_intent
from app.schemas.query_intent import QueryIntent
from app.services.recommendation_service import recommend_products

logger = logging.getLogger(__name__)


class ChatService:
    async def respond(self, message: str) -> AsyncIterator[dict[str, Any]]:
        yield {"type": "status", "message": "Finding matching products"}
        try:
            intent: QueryIntent | None = await extract_query_intent(message)
        except Exception:
            logger.exception("Intent extraction failed; using unfiltered pagination")
            intent = None
        products = await recommend_products(
            message,
            limit=10,
            intent=intent,
            extract_intent=False,
        )
        product_data = [
            product.model_dump(mode="json")
            if hasattr(product, "model_dump")
            else product
            for product in products
        ]
        yield {
            "type": "recommendations",
            "products": product_data,
            "filters": intent.model_dump(exclude_none=True) if intent else {},
        }
        yield {"type": "status", "message": "Writing response"}
        async for content in stream_recommendation_reply(message, product_data):
            yield {"type": "token", "content": content}
        yield {"type": "done"}


chat_service = ChatService()
