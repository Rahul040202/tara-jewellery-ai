"""Sales assistant orchestration for product discovery."""

from typing import Any

from app.services.search_service import search_products


async def recommend(message: str) -> dict[str, Any]:
    """Find products relevant to a customer's message."""
    products = await search_products(message)
    return {
        "message": "Here are a few pieces that may fit what you are looking for.",
        "products": products,
    }
