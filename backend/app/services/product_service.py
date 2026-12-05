"""Product catalog orchestration using the database integration classes."""

import logging
from typing import Any

from app.db import ChromaDB, MongoDB
from app.db.chroma.collections import ProductImagesCollection
from app.db.image_store import ImageStore, image_store
from app.domain.product import Product

logger = logging.getLogger(__name__)


class ProductService:
    def __init__(
        self,
        mongo: MongoDB,
        chroma: ChromaDB,
        images: ProductImagesCollection | None = None,
        image_files: ImageStore = image_store,
    ):
        self.mongo = mongo
        self.chroma = chroma
        # None skips image indexing, e.g. when the CLIP model is not loaded
        self.images = images
        self.image_files = image_files

    async def _index_images(self, products: list[Product]) -> None:
        if self.images is None:
            return
        try:
            await self.images.upsert_products(products)
        except Exception:
            logger.exception("Image indexing failed for %d product(s)", len(products))

    @staticmethod
    def _build_product_img_url(product: Product) -> str | None:
        category = (product.category or "").strip().lower()
        if category and product.product_id:
            # Relative, so it works on whatever host serves the API
            return f"/images/{category}/{product.product_id}.jpg"
        return product.image_url

    @classmethod
    def _with_product_img_url(cls, product: Product) -> Product:
        return product.model_copy(update={"image_url": cls._build_product_img_url(product)})

    async def list_products(self, **filters: Any) -> list[Product]:
        products = await self.mongo.get_products(**filters)
        return [self._with_product_img_url(product) for product in products]

    async def get_product(self, product_id: str) -> Product | None:
        product = await self.mongo.get_product(product_id)
        return self._with_product_img_url(product) if product else None

    async def create_product(self, product: Product) -> Product:
        domain_product = self._with_product_img_url(product)

        await self.mongo.insert_product(domain_product)
        await self.chroma.upsert_product(domain_product)
        await self._index_images([domain_product])
        return domain_product

    async def update_product(self, product_id: str, updates: dict[str, Any]) -> Product | None:
        if not await self.mongo.update_product(product_id, updates):
            return None
        product = await self.mongo.get_product(product_id)
        if product is not None:
            await self.chroma.upsert_product(product)
        return self._with_product_img_url(product) if product else None

    async def delete_products(self, product_ids: list[str]) -> tuple[int, list[str]]:
        unique_ids = list(dict.fromkeys(product_ids))
        existing = []
        for offset in range(0, len(unique_ids), 500):
            existing.extend(await self.mongo.get_products_by_ids(unique_ids[offset : offset + 500]))
        existing_ids = [product.product_id for product in existing]
        deleted = await self.mongo.delete_products(product_ids)
        if deleted:
            for product in existing:
                try:
                    self.image_files.delete(product.category, product.product_id)
                except ValueError:
                    logger.warning("Not deleting image for unsafe product id %r", product.product_id)
            await self.chroma.delete_products(product_ids)
            if self.images is not None:
                await self.images.delete_products(product_ids)
        return deleted, existing_ids[:deleted]

    async def create_products(self, products: list[Product]) -> list[Product]:
        domain_products = [self._with_product_img_url(product) for product in products]
        await self.mongo.upsert_products(domain_products)
        await self.chroma.upsert_products(domain_products)
        await self._index_images(domain_products)
        return domain_products

