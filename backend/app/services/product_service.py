"""Product catalog orchestration using the database integration classes."""

import logging
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.db import ChromaDB, MongoDB
from app.db.chroma.collections import ProductImagesCollection
from app.models.product import Product

logger = logging.getLogger(__name__)


class ProductService:
    def __init__(
        self,
        mongo: MongoDB | None = None,
        chroma: ChromaDB | None = None,
        images: ProductImagesCollection | None = None,
    ):
        self.mongo = mongo
        self.chroma = chroma
        # Only set at app startup so the CLIP model is loaded once
        self.images = images
        self.IMAGE_ROOT = Path(settings.image_root)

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
            return f"http://localhost:8000/images/{category}/{product.product_id}.jpg"
        return product.image_url

    @classmethod
    def _with_product_img_url(cls, product: Product) -> Product:
        return product.model_copy(update={"image_url": cls._build_product_img_url(product)})

    async def list_products(self, **filters: Any) -> list[Product]:
        mongo = self.mongo or MongoDB()
        try:
            products = await mongo.get_products(**filters)
            return [self._with_product_img_url(product) for product in products]
        finally:
            if self.mongo is None:
                await mongo.close()

    async def get_product(self, product_id: str) -> Product | None:
        mongo = self.mongo or MongoDB()
        try:
            product = await mongo.get_product(product_id)
            return self._with_product_img_url(product) if product else None
        finally:
            if self.mongo is None:
                await mongo.close()

    async def create_product(self, product: Product) -> Product:
        mongo, chroma = self.mongo or MongoDB(), self.chroma or ChromaDB()
        try:
            domain_product = self._with_product_img_url(product)

            await mongo.insert_product(domain_product)
            await chroma.upsert_product(domain_product)
            await self._index_images([domain_product])
            return domain_product
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()

    async def update_product(self, product_id: str, updates: dict[str, Any]) -> Product | None:
        mongo, chroma = self.mongo or MongoDB(), self.chroma or ChromaDB()
        try:
            if not await mongo.update_product(product_id, updates):
                return None
            product = await mongo.get_product(product_id)
            if product is not None:
                await chroma.upsert_product(product)
            return self._with_product_img_url(product) if product else None
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()

    async def delete_products(self, product_ids: list[str]) -> tuple[int, list[str]]:
        mongo, chroma = self.mongo or MongoDB(), self.chroma or ChromaDB()
        try:
            unique_ids = list(dict.fromkeys(product_ids))
            existing = []
            for offset in range(0, len(unique_ids), 500):
                existing.extend(await mongo.get_products_by_ids(unique_ids[offset : offset + 500]))
            existing_ids = [product.product_id for product in existing]
            deleted = await mongo.delete_products(product_ids)
            if deleted:
                for product in existing:
                    # Image folders are lowercase, like the image URLs
                    category = (product.category or "").strip().lower()
                    product_id = product.product_id
                    if (
                        product_id 
                        and 
                        Path(product_id).name == product_id
                    ):
                        image_path = self.IMAGE_ROOT / category / f"{product_id}.jpg"
                        image_path.unlink(missing_ok=True)
                await chroma.delete_products(product_ids)
                if self.images is not None:
                    await self.images.delete_products(product_ids)
            return deleted, existing_ids[:deleted]
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()

    async def create_products(self, products: list[Product]) -> list[Product]:
        mongo, chroma = self.mongo or MongoDB(), self.chroma or ChromaDB()
        try:
            domain_products = [self._with_product_img_url(product) for product in products]
            await mongo.upsert_products(domain_products)
            await chroma.upsert_products(domain_products)
            await self._index_images(domain_products)
            return domain_products
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()


product_service = ProductService()
async def list_products(**filters: Any) -> list[Product]:
    return await product_service.list_products(**filters)


async def get_product(product_id: str) -> Product | None:
    return await product_service.get_product(product_id)


async def create_product(product: Product) -> Product:
    return await product_service.create_product(product)


async def update_product(product_id: str, updates: dict[str, Any]) -> Product | None:
    return await product_service.update_product(product_id, updates)


async def create_products(products: list[Product]) -> list[Product]:
    return await product_service.create_products(products)


async def delete_products(product_ids: list[str]) -> tuple[int, list[str]]:
    return await product_service.delete_products(product_ids)
