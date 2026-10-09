"""Recommendation service built on product search."""

from typing import Any

from app.services.search_service import search_products


async def recommend_products(query: str, limit: int = 8) -> list[dict[str, Any]]:
    return await search_products(query, limit=limit)
