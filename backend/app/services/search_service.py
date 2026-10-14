"""Coordinates query embedding and vector retrieval."""

from typing import Any

from app.db.chroma.data_access import search_by_embedding
from app.db.mongo.collections import JewelleryProductsCollection
from app.models.product import Product
from app.services.embedding_service import embed_text


async def search_products(query: str, limit: int = 8) -> list[Product]:
    vector = await embed_text(query)
    product_ids = await search_by_embedding(vector, limit=limit)
    collection = JewelleryProductsCollection()
    try:
        return await collection.get_products_by_ids(product_ids)
    finally:
        await collection.close()
