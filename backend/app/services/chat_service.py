"""Chat response service and SSE event preparation."""

from collections.abc import AsyncIterator
from typing import Any

from app.agents.sales_agent import stream_recommendation_reply
from app.services.recommendation_service import recommend_products


class ChatService:
    async def respond(self, message: str) -> AsyncIterator[dict[str, Any]]:
        yield {"type": "status", "message": "Finding matching products"}
        products = await recommend_products(message)
        product_data = [
            product.model_dump(mode="json")
            if hasattr(product, "model_dump")
            else product
            for product in products
        ]
        yield {"type": "recommendations", "products": product_data}
        yield {"type": "status", "message": "Writing response"}
        async for content in stream_recommendation_reply(message, product_data):
            yield {"type": "token", "content": content}
        yield {"type": "done"}


chat_service = ChatService()
