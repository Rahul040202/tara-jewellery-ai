
"""Import jewellery products from JSON into MongoDB or ChromaDB."""

import argparse
import asyncio
import json
from pathlib import Path

from app.core.config import settings
from app.db.chroma.collections import ProductImagesCollection, ProductTextsCollection
from app.db.mongo.collections import JewelleryProductsCollection
from app.domain.product import Product


async def import_to_mongo(json_path: Path) -> None:
    products_collection = JewelleryProductsCollection()

    try:
        await products_collection.ping()
        await products_collection.ensure_indexes()

        imported_count = await products_collection.import_json(json_path)

        total_count = await products_collection.count_products()

        print(f"Processed {imported_count} products from {json_path}")
        print(f"Total products currently in MongoDB: {total_count}")

    finally:
        await products_collection.close()


async def import_to_chroma(json_path: Path) -> None:
    products_collection = ProductTextsCollection()

    try:
        await products_collection.ping()
        imported_count = await products_collection.import_json(json_path)
        total_count = await products_collection.count_products()

        print(f"Processed {imported_count} products from {json_path}")
        print(f"Total products currently in ChromaDB: {total_count}")
    finally:
        await products_collection.close()


def load_products(json_path: Path) -> list[Product]:
    with json_path.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    if isinstance(payload, dict):
        payload = payload.get("products") or []
    return [Product.model_validate(item) for item in payload]


async def update_image_metadata(json_path: Path) -> None:
    images_collection = ProductImagesCollection()
    try:
        await images_collection.ping()
        updated = await images_collection.update_metadata(load_products(json_path))
        print(f"Updated image metadata for {updated} products from {json_path}")
    finally:
        await images_collection.close()


async def import_to_chroma_images(json_path: Path, image_root: Path, reset: bool = False, batch_size: int = 64) -> None:
    products = load_products(json_path)

    images_collection = ProductImagesCollection(image_root=image_root)
    try:
        await images_collection.ping()
        if reset:
            await images_collection.reset()
            print("Cleared the product image collection")
        indexed = 0
        for start in range(0, len(products), batch_size):
            indexed += await images_collection.upsert_products(products[start : start + batch_size])
            print(f"Indexed {indexed}/{min(start + batch_size, len(products))} product images")

        total_count = await images_collection.count_products()
        print(f"Indexed {indexed} of {len(products)} products from {json_path}")
        print(f"Total product images currently in ChromaDB: {total_count}")
    finally:
        await images_collection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Idempotently import jewellery products into MongoDB or ChromaDB."
    )
    parser.add_argument(
        "json_path",
        type=Path,
        help="Path to the JSON product dataset",
    )
    parser.add_argument(
        "--db",
        choices=("mongo", "chroma", "images", "image-metadata"),
        default="mongo",
        help="Database to import into: mongo, chroma (text), images, or image-metadata "
        "(refresh image metadata without re-embedding) (default: mongo)",
    )
    parser.add_argument(
        "--image-root",
        type=Path,
        default=Path(settings.image_root),
        help="Root folder holding {category}/{product_id}.jpg images (used with --db images)",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop the image collection first (needed after changing the image model)",
    )
    args = parser.parse_args()

    if args.db == "images":
        asyncio.run(import_to_chroma_images(args.json_path, args.image_root, args.reset))
    elif args.db == "image-metadata":
        asyncio.run(update_image_metadata(args.json_path))
    else:
        importer = import_to_chroma if args.db == "chroma" else import_to_mongo
        asyncio.run(importer(args.json_path))
