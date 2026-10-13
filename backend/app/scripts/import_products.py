
"""Import jewellery products from JSON into MongoDB."""

import argparse
import asyncio
from pathlib import Path

from app.db.mongo.collections import JewelleryProductsCollection


async def main(json_path: Path) -> None:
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Idempotently import jewellery products into MongoDB."
    )
    parser.add_argument(
        "json_path",
        type=Path,
        help="Path to the JSON product dataset",
    )
    args = parser.parse_args()

    asyncio.run(main(args.json_path))
