"""Coordinates filtered vector retrieval and product document hydration."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from app.db import ChromaDB, MongoDB
from app.models.product import Product
from app.schemas.query_intent import QueryIntent

logger = logging.getLogger(__name__)


class SearchService:
    """Search Chroma with an embedding and hydrate matches from MongoDB."""

    def __init__(self) -> None:
        self.mongo: MongoDB | None = None
        self.chroma: ChromaDB | None = None

    @asynccontextmanager
    async def _clients(self) -> AsyncIterator[tuple[ChromaDB, MongoDB]]:
        """App-wide clients, or short-lived ones outside the app."""
        chroma = self.chroma or ChromaDB()
        mongo = self.mongo or MongoDB()
        try:
            yield chroma, mongo
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()

    async def embed_query(self, query: str) -> list[float]:
        async with self._clients() as (chroma, _):
            return await chroma.embedding_agent.create_embeddings_from_text(query)

    async def find_named_products(self, query: str, limit: int = 3) -> list[Product]:
        """Products the customer mentions by their full catalog name."""
        async with self._clients() as (_, mongo):
            return await mongo.find_products_named_in(query, limit=limit)

    async def catalog_overview(self, samples_per_category: int = 2) -> list[dict[str, Any]]:
        async with self._clients() as (_, mongo):
            return await mongo.catalog_overview(samples_per_category=samples_per_category)

    async def search_products(
        self,
        query: str,
        *,
        limit: int = 10,
        intent: QueryIntent | None = None,
        embedding: list[float] | None = None,
        named_products: list[Product] | None = None,
    ) -> list[Product]:
        """Named products first, then semantic matches for the filters.

        ``embedding`` and ``named_products`` can be passed in if precomputed.
        """
        if limit < 1:
            raise ValueError("limit must be positive")

        async with self._clients() as (chroma, mongo):
            if named_products is None:
                named_products = await mongo.find_products_named_in(query)
            if embedding is None:
                embedding = await chroma.embedding_agent.create_embeddings_from_text(query)

            # Named product: ignore inferred filters, keep neighbours in its category.
            if named_products:
                stages = [_category_intent(named_products[0])]
            else:
                stages = _relaxation_stages(intent)
            similar: list[Product] = []
            for stage in stages:
                similar = await self._semantic_search(
                    chroma, mongo, embedding, stage, limit + len(named_products)
                )
                if similar:
                    break

            seen = {product.product_id for product in named_products}
            merged = list(named_products) + [
                product for product in similar if product.product_id not in seen
            ]
            return merged[:limit]

    async def _semantic_search(
        self,
        chroma: ChromaDB,
        mongo: MongoDB,
        embedding: list[float],
        intent: QueryIntent | None,
        limit: int,
    ) -> list[Product]:
        where = intent.to_chroma_where() if intent else None
        try:
            result = await chroma.search_by_embedding(embedding, limit=limit, where=where)
            product_ids = _flatten_ids(result)
        except Exception:
            if where is None:
                raise
            logger.warning("Filtered Chroma query failed; using legacy filtering")
            product_ids = []

        if product_ids or where is None:
            return await mongo.get_products_by_ids(product_ids)

        # Legacy indexes can't match ``$contains``; filter a wider result in Python.
        result = await chroma.search_by_embedding(
            embedding, limit=min(max(limit * 25, 100), 500)
        )
        products = await mongo.get_products_by_ids(_flatten_ids(result))
        return [product for product in products if _matches_intent(product, intent)][:limit]


search_service = SearchService()


def _flatten_ids(result: dict[str, Any]) -> list[str]:
    raw_ids = result.get("ids") or []
    return [
        product_id
        for group in raw_ids
        for product_id in (group if isinstance(group, list) else [group])
    ]


def _category_intent(product: Product) -> QueryIntent | None:
    try:
        return QueryIntent(category=product.category) if product.category else None
    except ValueError:
        return None


def _relaxation_stages(intent: QueryIntent | None) -> list[QueryIntent | None]:
    """Full filters, then without styles/occasions. Hard constraints are never dropped."""
    if intent is None or intent.to_chroma_where() is None:
        return [None]
    stages: list[QueryIntent | None] = [intent]
    if intent.styles or intent.occasion:
        relaxed = intent.without_soft_filters()
        stages.append(relaxed if relaxed.to_chroma_where() is not None else None)
    return stages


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
    embedding: list[float] | None = None,
    named_products: list[Product] | None = None,
) -> list[Product]:
    """Compatibility function used by agents and recommendation services."""
    return await search_service.search_products(
        query,
        limit=limit,
        intent=intent,
        embedding=embedding,
        named_products=named_products,
    )
