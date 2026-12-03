"""Tests for ProductImagesCollection."""

from io import BytesIO
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from app.db.chroma.collections import ProductImagesCollection
from app.models.product import Product


def jpeg_bytes(color=(200, 160, 40)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (32, 32), color).save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture
def collection(tmp_path):
    instance = ProductImagesCollection(image_root=tmp_path)
    instance.embedding_agent.create_embeddings_from_images = AsyncMock(
        side_effect=lambda images: [[0.1, 0.2]] * len(images)
    )
    instance._upsert = AsyncMock()
    instance._get = AsyncMock()
    instance._delete = AsyncMock()
    instance._query = AsyncMock(
        return_value={"ids": [["ring-1", "ring-2"]], "distances": [[0.0, 0.5]]}
    )
    return instance


def add_image(root, category, product_id):
    path = root / category / f"{product_id}.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(jpeg_bytes())


@pytest.mark.asyncio
async def test_upsert_skips_products_without_images(collection, tmp_path):
    add_image(tmp_path, "rings", "ring-1")
    products = [
        Product(product_id="ring-1", category="Rings", metal="Gold", price=1000),
        Product(product_id="ring-missing", category="Rings"),
    ]

    assert await collection.upsert_products(products) == 1

    collection._upsert.assert_awaited_once()
    name, ids, embeddings, documents, metadatas = collection._upsert.await_args.args
    assert name == "product_images"
    assert ids == ["ring-1"]
    assert embeddings == [[0.1, 0.2]]
    assert documents == [str(tmp_path / "rings" / "ring-1.jpg")]
    assert metadatas == [{"category": "rings", "metal": "Gold", "price": 1000}]


@pytest.mark.asyncio
async def test_upsert_without_any_images_does_not_write(collection):
    assert await collection.upsert_products([Product(product_id="x", category="Rings")]) == 0
    collection._upsert.assert_not_awaited()
    collection.embedding_agent.create_embeddings_from_images.assert_not_awaited()


@pytest.mark.asyncio
async def test_search_returns_ids_with_cosine_similarity(collection):
    matches = await collection.search_by_embedding([0.1, 0.2], limit=2, where={"category": "rings"})

    assert matches == [("ring-1", 1.0), ("ring-2", 0.75)]
    collection._query.assert_awaited_once_with(
        "product_images",
        query_embeddings=[[0.1, 0.2]],
        n_results=2,
        where={"category": "rings"},
    )


@pytest.mark.asyncio
async def test_search_rejects_invalid_limit(collection):
    with pytest.raises(ValueError, match="limit must be positive"):
        await collection.search_by_embedding([0.1, 0.2], limit=0)
    collection._query.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_products_only_deletes_existing(collection):
    collection._get.return_value = {"ids": ["ring-1"]}

    assert await collection.delete_products(["ring-1", "missing"]) == 1
    collection._delete.assert_awaited_once_with("product_images", ids=["ring-1"])
