"""Coordinates filtered vector retrieval and product document hydration."""

from typing import Any

from app.db import ChromaDB, MongoDB
from app.models.product import Product
from app.schemas.query_intent import QueryIntent


class SearchService:
    """Search Chroma with an embedding and hydrate matches from MongoDB."""

    def __init__(self) -> None:
        self.mongo: MongoDB | None = None
        self.chroma: ChromaDB | None = None

    async def search_products(
        self,
        query: str,
        *,
        limit: int = 10,
        intent: QueryIntent | None = None,
    ) -> list[Product]:
        if limit < 1:
            raise ValueError("limit must be positive")

        chroma = self.chroma or ChromaDB()
        mongo = self.mongo or MongoDB()
        try:
            where = intent.to_chroma_where() if intent else None
            used_legacy_fallback = False
            try:
                result: dict[str, Any] = await chroma.search_similar_products(
                    query,
                    limit=limit,
                    where=where,
                )
            except Exception:
                if where is None:
                    raise
                used_legacy_fallback = True
                result = await chroma.search_similar_products(
                    query,
                    limit=min(max(limit * 25, 100), 500),
                )

            raw_ids = result.get("ids") or []
            product_ids = [
                product_id
                for group in raw_ids
                for product_id in (group if isinstance(group, list) else [group])
            ]
            if where and not product_ids:
                used_legacy_fallback = True
                result = await chroma.search_similar_products(
                    query,
                    limit=min(max(limit * 25, 100), 500),
                )
                raw_ids = result.get("ids") or []
                product_ids = [
                    product_id
                    for group in raw_ids
                    for product_id in (group if isinstance(group, list) else [group])
                ]

            products = await mongo.get_products_by_ids(product_ids)
            if used_legacy_fallback and intent is not None:
                products = [
                    product
                    for product in products
                    if _matches_intent(product, intent)
                ]
            return products[:limit]
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()


search_service = SearchService()


def _matches_intent(product: Product, intent: QueryIntent) -> bool:
    """Check extracted constraints against Mongo product data for legacy indexes."""
    for field in ("category", "target_gender", "metal", "metal_purity"):
        requested = getattr(intent, field)
        actual = getattr(product, field)
        if requested and (actual or "").casefold() != requested.casefold():
            return False

    for field in ("gemstones", "styles", "occasion"):
        actual_values = {value.casefold() for value in getattr(product, field)}
        if any(value.casefold() not in actual_values for value in getattr(intent, field)):
            return False

    if intent.min_price is not None and (
        product.price is None or product.price < intent.min_price
    ):
        return False
    if intent.max_price is not None and (
        product.price is None or product.price > intent.max_price
    ):
        return False
    return True


async def search_products(
    query: str,
    limit: int = 10,
    *,
    intent: QueryIntent | None = None,
) -> list[Product]:
    """Compatibility function used by agents and recommendation services."""
    return await search_service.search_products(query, limit=limit, intent=intent)
