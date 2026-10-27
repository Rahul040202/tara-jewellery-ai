"""Product catalog orchestration using the database integration classes."""

from typing import Any

from app.db import ChromaDB, MongoDB
from app.models.product import Product
from app.schemas.product import (
    ProductCreateRequest,
    ProductCreateResponse,
    ProductDeleteResponse,
    ProductGetByIdResponse,
    ProductSchema,
    ProductUpdateResponse,
)


def _product_response(product: Product) -> ProductGetByIdResponse:
    values = product.model_dump()
    category = (product.category or "").strip().lower()
    if category and product.product_id:
        values["image_url"] = f"http://localhost:8000/images/{category}/{product.product_id}.jpg"
    return ProductGetByIdResponse.model_validate(values)


class ProductService:
    def __init__(self, mongo: MongoDB | None = None, chroma: ChromaDB | None = None):
        self.mongo = mongo
        self.chroma = chroma

    async def list_products(self, **filters: Any) -> list[ProductGetByIdResponse]:
        mongo = self.mongo or MongoDB()
        try:
            products = await mongo.get_products(**filters)
            return [_product_response(product) for product in products]
        finally:
            if self.mongo is None:
                await mongo.close()

    async def get_product(self, product_id: str) -> ProductGetByIdResponse | None:
        mongo = self.mongo or MongoDB()
        try:
            product = await mongo.get_product(product_id)
            return _product_response(product) if product else None
        finally:
            if self.mongo is None:
                await mongo.close()

    async def create_product(self, product: ProductCreateRequest) -> ProductCreateResponse:
        mongo, chroma = self.mongo or MongoDB(), self.chroma or ChromaDB()
        try:
            domain_product = Product.model_validate(product.model_dump())
            await mongo.insert_product(domain_product)
            await chroma.upsert_product(domain_product)
            return ProductCreateResponse(product_id=domain_product.product_id, created=True)
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()

    async def update_product(self, product_id: str, updates: dict[str, Any]) -> ProductUpdateResponse | None:
        mongo, chroma = self.mongo or MongoDB(), self.chroma or ChromaDB()
        try:
            if not await mongo.update_product(product_id, updates):
                return None
            product = await mongo.get_product(product_id)
            if product is not None:
                await chroma.upsert_product(product)
            return ProductUpdateResponse(product=ProductSchema.model_validate(product.model_dump())) if product else None
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()

    async def delete_products(self, product_ids: list[str]) -> ProductDeleteResponse:
        mongo, chroma = self.mongo or MongoDB(), self.chroma or ChromaDB()
        try:
            unique_ids = list(dict.fromkeys(product_ids))
            existing = []
            for offset in range(0, len(unique_ids), 500):
                existing.extend(await mongo.get_products_by_ids(unique_ids[offset : offset + 500]))
            existing_ids = [product.product_id for product in existing]
            deleted = await mongo.delete_products(product_ids)
            if deleted:
                await chroma.delete_products(product_ids)
            return ProductDeleteResponse(deleted=deleted, product_ids=existing_ids[:deleted])
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()

    async def create_products(self, products: list[ProductCreateRequest]) -> list[ProductSchema]:
        mongo, chroma = self.mongo or MongoDB(), self.chroma or ChromaDB()
        try:
            domain_products = [Product.model_validate(product.model_dump()) for product in products]
            await mongo.upsert_products(domain_products)
            await chroma.upsert_products(domain_products)
            return [ProductSchema.model_validate(product.model_dump()) for product in domain_products]
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.chroma is None:
                await chroma.close()


product_service = ProductService()
async def list_products(**filters: Any) -> list[ProductGetByIdResponse]:
    return await product_service.list_products(**filters)


async def get_product(product_id: str) -> ProductGetByIdResponse | None:
    return await product_service.get_product(product_id)


async def create_product(product: ProductCreateRequest) -> ProductCreateResponse:
    return await product_service.create_product(product)


async def update_product(product_id: str, updates: dict[str, Any]) -> ProductUpdateResponse | None:
    return await product_service.update_product(product_id, updates)


async def create_products(products: list[ProductCreateRequest]) -> list[ProductSchema]:
    return await product_service.create_products(products)


async def delete_products(product_ids: list[str]) -> ProductDeleteResponse:
    return await product_service.delete_products(product_ids)
