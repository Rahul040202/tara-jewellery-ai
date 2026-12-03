"""ChromaDB operations for image embeddings of jewellery products."""

import logging
from pathlib import Path
from typing import Any

from app.agents.embedding import ImageEmbeddingAgent
from app.core.config import settings
from app.db.chroma.base import ChromaCollectionBase
from app.models.product import Product

logger = logging.getLogger(__name__)

COLLECTION_NAME = "product_images"
_METADATA_FIELDS = ("category", "metal", "metal_purity", "target_gender", "price")


class ProductImagesCollection(ChromaCollectionBase):
    """Upsert and similarity search for product image embeddings."""

    def __init__(
        self,
        embedding_agent: ImageEmbeddingAgent | None = None,
        image_root: str | Path | None = None,
    ) -> None:
        super().__init__()
        self.embedding_agent = embedding_agent or ImageEmbeddingAgent()
        self.image_root = Path(image_root or settings.image_root)

    def image_path(self, product: Product) -> Path:
        category = (product.category or "").strip().lower()
        return self.image_root / category / f"{product.product_id}.jpg"

    async def upsert_product(self, product: Product) -> bool:
        return await self.upsert_products([product]) == 1

    async def upsert_products(self, products: list[Product]) -> int:
        """Embed and upsert products that have an image on disk; returns the count indexed."""
        ids, images, documents, metadatas = [], [], [], []
        for product in products:
            path = self.image_path(product)
            try:
                image = self.embedding_agent.load_image(path)
            except ValueError:
                logger.warning("Skipping %s: no readable image at %s", product.product_id, path)
                continue
            ids.append(product.product_id)
            images.append(image)
            documents.append(str(path))
            metadatas.append(self._metadata(product))

        if not ids:
            return 0
        embeddings = await self.embedding_agent.create_embeddings_from_images(images)
        await self._upsert(COLLECTION_NAME, ids, embeddings, documents, metadatas)
        return len(ids)

    async def search_by_embedding(
        self,
        embedding: list[float],
        *,
        limit: int = 12,
        where: dict[str, Any] | None = None,
    ) -> list[tuple[str, float]]:
        """Return (product_id, cosine similarity) pairs, most similar first."""
        if limit < 1:
            raise ValueError("limit must be positive")
        result = await self._query(
            COLLECTION_NAME,
            query_embeddings=[embedding],
            n_results=limit,
            where=where,
        )
        ids = (result.get("ids") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        # Squared L2 between unit vectors: d = 2 - 2cos
        return [(product_id, 1 - distance / 2) for product_id, distance in zip(ids, distances)]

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

    async def reset(self) -> None:
        """Drop and recreate the collection, e.g. after switching to a model with another vector size."""
        client = await self.get_client()
        if COLLECTION_NAME in {getattr(c, "name", c) for c in await client.list_collections()}:
            await client.delete_collection(COLLECTION_NAME)
        await self._get_collection(COLLECTION_NAME)

    @staticmethod
    def _metadata(product: Product) -> dict[str, Any]:
        metadata = {
            field: getattr(product, field)
            for field in _METADATA_FIELDS
            if getattr(product, field) is not None
        }
        if "category" in metadata:
            metadata["category"] = metadata["category"].strip().lower()
        return metadata
