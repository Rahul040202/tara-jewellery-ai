"""Product ingestion orchestration."""

from app.db.chroma.collections.product_images import ProductImagesCollection
from app.db.chroma.collections.product_texts import ProductTextsCollection
from app.db.mongo.collections.jewellery_products import JewelleryProductsCollection


async def _ingest(
    mongo_products: JewelleryProductsCollection,
    collection: ProductTextsCollection | ProductImagesCollection,
) -> dict[str, int | str]:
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

        ingested += await collection.upsert_products(products)
        skip += len(products)

        if len(products) < batch_size:
            break

    return {"status": "completed", "ingested": ingested}


async def ingest_products(
    mongo_products: JewelleryProductsCollection,
    chroma_product_texts: ProductTextsCollection,
) -> dict[str, int | str]:
    """Upsert all MongoDB products into the Chroma text collection."""
    return await _ingest(mongo_products, chroma_product_texts)


async def ingest_product_images(
    mongo_products: JewelleryProductsCollection,
    chroma_product_images: ProductImagesCollection,
) -> dict[str, int | str]:
    """Upsert image embeddings for all MongoDB products into Chroma."""
    return await _ingest(mongo_products, chroma_product_images)
