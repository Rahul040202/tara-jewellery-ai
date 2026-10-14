"""Product catalog operations."""

from typing import Any

from app.db.mongo.collections.jewellery_products import JewelleryProductsCollection
from app.models.product import Product


async def list_products(**filters: Any) -> list[Product]:
    collection = JewelleryProductsCollection()
    try:
        return await collection.get_products(**filters)
    finally:
        await collection.close()


async def get_product(product_id: str) -> Product | None:
    collection = JewelleryProductsCollection()
    try:
        return await collection.get_product(product_id)
    finally:
        await collection.close()


async def create_product(product: Product) -> Product:
    collection = JewelleryProductsCollection()
    try:
        await collection.insert_product(product)
        return product
    finally:
        await collection.close()


async def update_product(product_id: str, updates: dict[str, Any]) -> Product | None:
    collection = JewelleryProductsCollection()
    try:
        if not await collection.update_product(product_id, updates):
            return None
        return await collection.get_product(product_id)
    finally:
        await collection.close()


async def delete_product(product_id: str) -> bool:
    collection = JewelleryProductsCollection()
    try:
        return await collection.delete_product(product_id)
    finally:
        await collection.close()
