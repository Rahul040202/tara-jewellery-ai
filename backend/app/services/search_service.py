"""Coordinates filtered vector retrieval and product document hydration."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from app.db import ChromaDB, MongoDB
from app.models.product import Product
from app.schemas.query_intent import QueryIntent

logger = logging.getLogger(__name__)

# Sort key per sort option, and whether it is descending
_SORTS = {
    "price_asc": ("price", False),
    "price_desc": ("price", True),
    "weight_asc": ("weight_grams", False),
    "weight_desc": ("weight_grams", True),
}


@dataclass
class SearchResult:
    products: list[Product]
    # Filters dropped to find anything, e.g. ["style", "stone"]
    relaxed: list[str] = field(default_factory=list)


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

    async def get_products(self, product_ids: list[str]) -> list[Product]:
        """Products in the order given; unknown ids are skipped."""
        async with self._clients() as (_, mongo):
            return await mongo.get_products_by_ids(product_ids)

    async def best_distance(self, embedding: list[float]) -> float | None:
        """Distance to the closest product text; large means the query is off-catalog."""
        async with self._clients() as (chroma, _):
            result = await chroma.search_by_embedding(embedding, limit=1)
        distances = result.get("distances") or []
        return float(distances[0][0]) if distances and distances[0] else None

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
        result = await self.search(
            query, limit=limit, intent=intent, embedding=embedding, named_products=named_products
        )
        return result.products

    async def search(
        self,
        query: str,
        *,
        limit: int = 10,
        intent: QueryIntent | None = None,
        embedding: list[float] | None = None,
        named_products: list[Product] | None = None,
        exclude_ids: list[str] | None = None,
    ) -> SearchResult:
        """Named products first, then semantic matches for the filters.

        ``embedding`` and ``named_products`` can be passed in if precomputed. ``exclude_ids``
        skips products already shown, for "show more".
        """
        if limit < 1:
            raise ValueError("limit must be positive")
        exclude = set(exclude_ids or [])

        async with self._clients() as (chroma, mongo):
            if named_products is None:
                named_products = await mongo.find_products_named_in(query)
            named_products = [p for p in named_products if p.product_id not in exclude]

            # Named product: ignore inferred filters, keep neighbours in its category.
            if named_products:
                stages = [(_category_intent(named_products[0]), [])]
            else:
                stages = _relaxation_stages(intent)
            wanted = limit + len(named_products) + len(exclude)
            similar: list[Product] = []
            relaxed: list[str] = []
            for stage, relaxed in stages:
                if stage is not None and stage.sort:
                    similar = await self._sorted(chroma, mongo, stage, exclude, wanted)
                else:
                    if embedding is None:
                        embedding = await chroma.embedding_agent.create_embeddings_from_text(query)
                    similar = await self._semantic_search(chroma, mongo, embedding, stage, wanted)
                similar = [product for product in similar if product.product_id not in exclude]
                if similar:
                    break

            seen = {product.product_id for product in named_products}
            merged = list(named_products) + [
                product for product in similar if product.product_id not in seen
            ]
            return SearchResult(merged[:limit], relaxed if similar else [])

    async def _sorted(
        self, chroma: ChromaDB, mongo: MongoDB, intent: QueryIntent, exclude: set[str], limit: int
    ) -> list[Product]:
        """Every product matching the filters, ordered by price or weight."""
        key, descending = _SORTS[intent.sort]
        ids, metadatas = await chroma.get_metadatas(intent.to_chroma_where())
        rows = [
            (metadata[key], product_id)
            for product_id, metadata in zip(ids, metadatas)
            if product_id not in exclude and isinstance((metadata or {}).get(key), (int, float))
        ]
        rows.sort(reverse=descending)
        return await mongo.get_products_by_ids([product_id for _, product_id in rows[:limit]])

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
        return [product for product in products if intent.matches(product)][:limit]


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


def _relaxation_stages(intent: QueryIntent | None) -> list[tuple[QueryIntent | None, list[str]]]:
    """Full filters, then fewer of the descriptive ones, each with what was dropped.

    Hard constraints (category, who it's for, purity, price, weight, exclusions) are never dropped.
    """
    if intent is None or not (intent.has_filters() or intent.sort):
        return [(None, [])]
    stages = [(intent, [])]
    steps = (
        ("style", {"styles": [], "occasion": [], "look": None}),
        # A named stone falls back to any coloured stone
        ("stone", {"stone_types": [], "stone_colours": [], "gemstones": _with_stone(intent)}),
        ("gold colour", {"metal_colours": []}),
    )
    current, dropped = intent, []
    for name, update in steps:
        relaxed = current.model_copy(update=update)
        if relaxed.model_dump() == current.model_dump():
            continue
        current, dropped = relaxed, [*dropped, name]
        usable = current.has_filters() or current.sort
        stages.append((current if usable else None, dropped))
    return stages


def _with_stone(intent: QueryIntent) -> list[str]:
    if intent.stone_types or intent.stone_colours:
        return list(dict.fromkeys([*intent.gemstones, "Stone"]))
    return list(intent.gemstones)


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
