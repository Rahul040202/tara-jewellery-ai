"""Rename metal_colors/stone_colors to metal_colours/stone_colours in MongoDB and ChromaDB.

Safe to run more than once. Chroma records keep their embeddings; only metadata keys change.
Run in the api container:

    python -m app.scripts.migrate_colour_fields --dry-run
    python -m app.scripts.migrate_colour_fields
"""

import argparse
import asyncio

from app.db.chroma.base import ChromaCollectionBase
from app.db.chroma.collections.product_images import COLLECTION_NAME as PRODUCT_IMAGES
from app.db.chroma.collections.product_texts import COLLECTION_NAME as PRODUCT_TEXTS
from app.db.mongo.collections import JewelleryProductsCollection
from app.db.mongo.collections.jewellery_products import COLLECTION_NAME as PRODUCTS

RENAMES = {"metal_colors": "metal_colours", "stone_colors": "stone_colours"}
_PAGE = 500


async def migrate_mongo(dry_run: bool) -> None:
    mongo = JewelleryProductsCollection()
    try:
        products = mongo.database[PRODUCTS]
        renames = {**RENAMES, **{f"attribute_sources.{old}": f"attribute_sources.{new}" for old, new in RENAMES.items()}}
        stale = {"$or": [{field: {"$exists": True}} for field in renames]}
        count = await products.count_documents(stale)
        if not dry_run and count:
            await products.update_many(stale, {"$rename": renames})
        print(f"MongoDB {PRODUCTS}: {count} documents {'to update' if dry_run else 'updated'}")
    finally:
        await mongo.close()


def _renamed(metadata: dict) -> dict:
    changes = {}
    for old, new in RENAMES.items():
        if old in metadata:
            changes[old] = None
            changes[new] = metadata.get(new, metadata[old])
    return changes


async def migrate_chroma(name: str, dry_run: bool) -> None:
    chroma = ChromaCollectionBase()
    try:
        collection = await chroma._get_collection(name)
        updated = offset = 0
        while True:
            page = await collection.get(limit=_PAGE, offset=offset, include=["metadatas"])
            ids = page["ids"]
            if not ids:
                break
            stale = [i for i, metadata in enumerate(page["metadatas"]) if metadata and RENAMES.keys() & metadata.keys()]
            if stale and not dry_run:
                # Chroma merges metadata on write; a None value deletes the old key
                await collection.update(
                    ids=[ids[i] for i in stale],
                    metadatas=[_renamed(page["metadatas"][i]) for i in stale],
                )
            updated += len(stale)
            offset += len(ids)
        print(f"ChromaDB {name}: {updated} records {'to update' if dry_run else 'updated'}")
    finally:
        await chroma.close()


async def main(dry_run: bool) -> None:
    await migrate_mongo(dry_run)
    for name in (PRODUCT_TEXTS, PRODUCT_IMAGES):
        await migrate_chroma(name, dry_run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="Report what would change without writing")
    asyncio.run(main(parser.parse_args().dry_run))
