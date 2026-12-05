"""ChromaDB operations for image embeddings of jewellery products."""

import asyncio
import logging
from pathlib import Path
from typing import Any

import numpy as np

from app.agents.embedding import ImageEmbeddingAgent
from app.agents.embedding.image_preprocessing import cached_cut_out
from app.core.config import settings
from app.db.chroma.base import ChromaCollectionBase
from app.db.image_store import ImageStore
from app.domain.product import Product

logger = logging.getLogger(__name__)

COLLECTION_NAME = "product_images"
_METADATA_FIELDS = (
    "category", "metal", "metal_purity", "target_gender", "price",
    "metal_colours", "stone_types", "stone_colours", "look",
)


class ProductImagesCollection(ChromaCollectionBase):
    """Upsert and similarity search for product image embeddings."""

    def __init__(
        self,
        embedding_agent: ImageEmbeddingAgent | None = None,
        image_root: str | Path | None = None,
        cutout_cache: str | Path | None = settings.image_cutout_cache,
    ) -> None:
        super().__init__()
        self.embedding_agent = embedding_agent or ImageEmbeddingAgent()
        self.image_files = ImageStore(image_root)
        self.cutout_cache = Path(cutout_cache) if cutout_cache else None

    async def ensure_ready(self) -> None:
        """Create the collection if it is missing."""
        await self._get_collection(COLLECTION_NAME)

    def image_path(self, product: Product) -> Path:
        return self.image_files.path(product.category, product.product_id)

    async def upsert_product(self, product: Product) -> bool:
        return await self.upsert_products([product]) == 1

    async def upsert_products(self, products: list[Product]) -> int:
        """Embed and upsert products that have an image on disk; returns the count indexed."""
        ids, images, documents, metadatas = [], [], [], []
        for product in products:
            try:
                path = self.image_path(product)
                cutout = await asyncio.to_thread(cached_cut_out, path, self.cutout_cache)
            except (ValueError, OSError):
                logger.warning("Skipping %s: no readable image", product.product_id)
                continue
            ids.append(product.product_id)
            images.append(cutout.image)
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

    async def get_embeddings(
        self, product_ids: list[str] | None = None
    ) -> tuple[list[str], np.ndarray, list[dict[str, Any]]]:
        """Stored ids, embeddings and metadata; every product when product_ids is None."""
        result = await self._get(COLLECTION_NAME, ids=product_ids, include=["embeddings", "metadatas"])
        embeddings = result.get("embeddings")
        matrix = np.asarray(embeddings if embeddings is not None else [], dtype=np.float32)
        return result.get("ids") or [], matrix, result.get("metadatas") or []

    async def update_metadata(self, products: list[Product]) -> int:
        """Refresh stored metadata without re-embedding the images."""
        existing = set((await self._get(COLLECTION_NAME, ids=[p.product_id for p in products], include=[])).get("ids") or [])
        products = [product for product in products if product.product_id in existing]
        if products:
            collection = await self._get_collection(COLLECTION_NAME)
            await collection.update(
                ids=[product.product_id for product in products],
                metadatas=[self._metadata(product) for product in products],
            )
        return len(products)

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
        # Chroma rejects empty lists
        metadata = {
            field: getattr(product, field)
            for field in _METADATA_FIELDS
            if getattr(product, field) not in (None, [])
        }
        if "category" in metadata:
            metadata["category"] = metadata["category"].strip().lower()
        return metadata
