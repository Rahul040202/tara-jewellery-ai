
"""Import jewellery products from JSON into MongoDB or ChromaDB."""

import argparse
import asyncio
from pathlib import Path

from app.db.chroma.collections import ProductTextsCollection
from app.db.mongo.collections import JewelleryProductsCollection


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
        choices=("mongo", "chroma"),
        default="mongo",
        help="Database to import into (default: mongo)",
    )
    args = parser.parse_args()

    importer = import_to_chroma if args.db == "chroma" else import_to_mongo
    asyncio.run(importer(args.json_path))
