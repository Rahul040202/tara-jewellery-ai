"""Tests for the colour field migration."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.scripts import migrate_colour_fields as migration


def chroma_collection(metadatas):
    collection = MagicMock()
    page = {"ids": [f"p{i}" for i in range(len(metadatas))], "metadatas": metadatas}
    collection.get = AsyncMock(side_effect=[page, {"ids": [], "metadatas": []}])
    collection.update = AsyncMock()
    return collection


@pytest.fixture
def chroma(monkeypatch):
    def install(collection):
        monkeypatch.setattr(migration.ChromaCollectionBase, "_get_collection", AsyncMock(return_value=collection))
    return install


async def test_chroma_moves_values_and_deletes_old_keys_on_stale_records(chroma):
    collection = chroma_collection([
        {"category": "rings", "metal_colors": ["rose"], "stone_colors": ["red"]},
        {"category": "rings", "metal_colours": ["yellow"]},
    ])
    chroma(collection)

    await migration.migrate_chroma("product_texts", dry_run=False)

    collection.update.assert_awaited_once_with(
        ids=["p0"],
        metadatas=[{"metal_colors": None, "metal_colours": ["rose"], "stone_colors": None, "stone_colours": ["red"]}],
    )


async def test_chroma_keeps_existing_new_key_when_both_are_present(chroma):
    collection = chroma_collection([{"metal_colors": ["rose"], "metal_colours": ["yellow"]}])
    chroma(collection)

    await migration.migrate_chroma("product_texts", dry_run=False)

    collection.update.assert_awaited_once_with(
        ids=["p0"], metadatas=[{"metal_colors": None, "metal_colours": ["yellow"]}]
    )


async def test_chroma_dry_run_does_not_write(chroma):
    collection = chroma_collection([{"metal_colors": ["rose"]}])
    chroma(collection)

    await migration.migrate_chroma("product_images", dry_run=True)

    collection.update.assert_not_awaited()


async def test_mongo_renames_top_level_and_attribute_source_keys(monkeypatch):
    products = MagicMock()
    products.count_documents = AsyncMock(return_value=3)
    products.update_many = AsyncMock()
    mongo = MagicMock(database={migration.PRODUCTS: products}, close=AsyncMock())
    monkeypatch.setattr(migration, "JewelleryProductsCollection", lambda: mongo)

    await migration.migrate_mongo(dry_run=False)

    stale, update = products.update_many.await_args.args
    assert update == {"$rename": {
        "metal_colors": "metal_colours",
        "stone_colors": "stone_colours",
        "attribute_sources.metal_colors": "attribute_sources.metal_colours",
        "attribute_sources.stone_colors": "attribute_sources.stone_colours",
    }}
    assert {"metal_colors": {"$exists": True}} in stale["$or"]
    mongo.close.assert_awaited_once()
