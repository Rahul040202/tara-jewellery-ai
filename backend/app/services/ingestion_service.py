"""Product ingestion orchestration."""

from app.db.chroma.collections.product_texts import ProductTextsCollection
from app.db.mongo.collections.jewellery_products import JewelleryProductsCollection


async def ingest_products(
    mongo_products: JewelleryProductsCollection,
    chroma_product_texts: ProductTextsCollection,
) -> dict[str, int | str]:
    """Upsert all MongoDB products into the Chroma text collection."""
    batch_size = 100
    skip = 0
    ingested = 0

    while True:
        products = await mongo_products.get_products(
            limit=batch_size,
            skip=skip,
            sort_by="name",
        )
        if not products:
            break

        ingested += await chroma_product_texts.upsert_products(products)
        skip += len(products)

        if len(products) < batch_size:
            break

    return {"status": "completed", "ingested": ingested}
