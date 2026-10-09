"""Product catalog operations."""

from typing import Any

from app.db.mongodb.data_access import get_product_by_id, get_products


async def list_products(limit: int = 50) -> list[dict[str, Any]]:
    return await get_products(limit=limit)


async def get_product(product_id: str) -> dict[str, Any] | None:
    return await get_product_by_id(product_id)
