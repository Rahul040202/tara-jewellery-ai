"""Product document access layer."""

from typing import Any


async def get_products_by_ids(product_ids: list[str]) -> list[dict[str, Any]]:
    """Load product documents in the order returned by vector search."""
    if not product_ids:
        return []
    raise RuntimeError("MongoDB is not configured")


async def get_products(limit: int = 50) -> list[dict[str, Any]]:
    if limit < 1:
        return []
    raise RuntimeError("MongoDB is not configured")


async def get_product_by_id(product_id: str) -> dict[str, Any] | None:
    if not product_id:
        return None
    raise RuntimeError("MongoDB is not configured")
