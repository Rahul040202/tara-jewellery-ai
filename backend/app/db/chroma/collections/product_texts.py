"""ChromaDB operations for text representations of jewellery products."""

import json
from pathlib import Path
from typing import Any

from app.agents.embedding import TextEmbeddingAgent
from app.db.chroma.base import ChromaCollectionBase
from app.models.product import Product


COLLECTION_NAME = "product_texts"
_PRODUCT_FIELDS = set(Product.model_fields)
_LIST_FIELDS = ("gemstones", "styles", "occasion", "metal_colours", "stone_types", "stone_colours")


class ProductTextsCollection(ChromaCollectionBase):
    """CRUD and similarity search for text indexed products."""

    def __init__(self,embedding_agent: TextEmbeddingAgent|None = None) -> None:
        super().__init__()
        self.embedding_agent = embedding_agent or TextEmbeddingAgent()

    async def ensure_ready(self) -> None:
        """Create the collection if it is missing."""
        await self._get_collection(COLLECTION_NAME)

    async def add_product(self, product: Product) -> bool:
        ids, embeddings, documents, metadatas = await self._prepare_products([product])
        await self._add(COLLECTION_NAME, ids, embeddings, documents, metadatas)
        return True

    async def add_products(self, products: list[Product]) -> int:
        if not products:
            return 0
        ids, embeddings, documents, metadatas = await self._prepare_products(products)
        await self._add(COLLECTION_NAME, ids, embeddings, documents, metadatas)
        return len(products)

    async def upsert_product(self, product: Product) -> bool:
        return await self.upsert_products([product]) == 1

    async def upsert_products(self, products: list[Product]) -> int:
        if not products:
            return 0
        ids, embeddings, documents, metadatas = await self._prepare_products(products)
        await self._upsert(COLLECTION_NAME, ids, embeddings, documents, metadatas)
        return len(products)

    async def import_json(self, file_path: str | Path) -> int:
        """Idempotently import products from a JSON array or products object."""
        path = Path(file_path)
        with path.open("r", encoding="utf-8") as file:
            payload = json.load(file)

        if isinstance(payload, dict):
            payload = payload.get("products")
        if not isinstance(payload, list):
            raise ValueError(
                "JSON must contain an array of products or a "
                "{'products': [...]} object"
            )

        products = [Product.model_validate(item) for item in payload]
        ids = [product.product_id for product in products]
        if any(not product_id.strip() for product_id in ids):
            raise ValueError("Every product must have a non-empty 'product_id'")
        if len(ids) != len(set(ids)):
            raise ValueError("JSON contains duplicate product IDs")

        return await self.upsert_products(products)

    async def update_product(
        self,
        product_id: str,
        updates: dict[str, Any],
    ) -> bool:
        current = await self.get_product(product_id)
        if current is None:
            return False

        clean_updates = {
            key: value
            for key, value in updates.items()
            if key in _PRODUCT_FIELDS and key != "product_id"
        }
        if not clean_updates:
            return False

        merged = current.model_dump(exclude_none=True)
        merged.update(clean_updates)
        updated_product = Product.model_validate(merged)
        ids, embeddings, documents, metadatas = await self._prepare_products(
            [updated_product]
        )
        await self._update(COLLECTION_NAME, ids, embeddings, documents, metadatas)
        return True

    async def search_similar_products(
        self,
        query: str,
        *,
        limit: int = 10,
        where: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if limit < 1:
            raise ValueError("limit must be positive")
        embedding = await self.embedding_agent.create_embeddings_from_text(query)
        return await self._query(
            COLLECTION_NAME,
            query_embeddings=[embedding],
            n_results=limit,
            where=where,
        )

    async def search_by_embedding(
        self,
        embedding: list[float],
        *,
        limit: int = 10,
        where: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if limit < 1:
            raise ValueError("limit must be positive")
        return await self._query(
            COLLECTION_NAME,
            query_embeddings=[embedding],
            n_results=limit,
            where=where,
        )

    async def get_product(self, product_id: str) -> Product | None:
        result = await self._get(COLLECTION_NAME, ids=[product_id])
        products = self._products_from_result(result)
        return products[0] if products else None

    async def get_products(
        self,
        *,
        product_ids: list[str] | None = None,
        where: dict[str, Any] | None = None,
        limit: int | None = 50,
        offset: int = 0,
    ) -> list[Product]:
        if limit is not None and limit < 1:
            raise ValueError("limit must be positive")
        if offset < 0:
            raise ValueError("offset must be non-negative")
        if product_ids is not None and not product_ids:
            return []
        result = await self._get(
            COLLECTION_NAME,
            ids=product_ids,
            where=where,
            limit=limit,
            offset=offset,
        )
        return self._products_from_result(result)

    async def get_metadatas(self, where: dict[str, Any] | None = None) -> tuple[list[str], list[dict[str, Any]]]:
        """Ids and metadata of every product matching ``where``, without documents."""
        result = await self._get(COLLECTION_NAME, where=where, include=["metadatas"])
        return list(result.get("ids") or []), list(result.get("metadatas") or [])

    async def delete_product(self, product_id: str) -> bool:
        if await self.get_product(product_id) is None:
            return False
        await self._delete(COLLECTION_NAME, ids=[product_id])
        return True

    async def delete_products(self, product_ids: list[str]) -> int:
        if not product_ids:
            return 0
        result = await self._get(COLLECTION_NAME, ids=product_ids)
        existing = result.get("ids", [])
        if existing:
            await self._delete(COLLECTION_NAME, ids=existing)
        return len(existing)

    async def count_products(self) -> int:
        return await self._count(COLLECTION_NAME)

    async def check_connection(self) -> bool:
        return await self.ping()

    async def _prepare_products(
        self,
        products: list[Product],
    ) -> tuple[list[str], list[list[float]], list[str], list[dict[str, Any]]]:
        ids = [product.product_id for product in products]
        if any(not product_id.strip() for product_id in ids):
            raise ValueError("Every product must have a non-empty 'product_id'")
        if len(ids) != len(set(ids)):
            raise ValueError("Input contains duplicate product IDs")

        embeddings: list[list[float]] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []
        for product in products:
            document = await self.embedding_agent.product_to_text(product)
            documents.append(document)
            embeddings.append(
                await self.embedding_agent.create_embeddings_from_text(document)
            )
            metadata: dict[str, Any] = {}
            for field, value in product.model_dump(exclude_none=True).items():
                if isinstance(value, list):
                    if value:
                        metadata[field] = value
                elif isinstance(value, (str, int, float, bool)):
                    metadata[field] = value
            metadatas.append(metadata)
        return ids, embeddings, documents, metadatas

    @staticmethod
    def _products_from_result(result: dict[str, Any]) -> list[Product]:
        products = []
        for metadata in result.get("metadatas") or []:
            values = dict(metadata or {})
            for field in _LIST_FIELDS:
                value = values.get(field)
                if isinstance(value, str):
                    try:
                        values[field] = json.loads(value)
                    except json.JSONDecodeError:
                        values[field] = [value]
                elif value is None:
                    values[field] = []
            products.append(Product.model_validate(values))
        return products
