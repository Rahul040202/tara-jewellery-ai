
"""Major tests for ProductTextsCollection."""

from unittest.mock import AsyncMock

import pytest

from app.db.chroma.collections import ProductTextsCollection
from app.domain.product import Product


@pytest.fixture
def product():
    return Product(
        product_id="test-bangle-1",
        name="Grace Gold Bangle",
        category="Bangles",
        target_gender="Women",
        metal="Gold",
        metal_purity="18K",
        gemstones=[],
        styles=["Bestsellers"],
        occasion=["Modern"],
        price=73312.0,
        size="45 * 55 MM",
        weight_grams=4.889,
        description="Test gold bangle.",
    )


@pytest.fixture
def collection():
    instance = ProductTextsCollection()
    instance.embedding_agent.product_to_text = AsyncMock(
        return_value="name: Grace Gold Bangle | category: Bangles"
    )
    instance.embedding_agent.create_embeddings_from_text = AsyncMock(
        return_value=[0.1, 0.2, 0.3]
    )

    instance._add = AsyncMock()
    instance._upsert = AsyncMock()
    instance._update = AsyncMock()
    instance._get = AsyncMock()
    instance._delete = AsyncMock()
    instance._count = AsyncMock(return_value=3)
    instance._query = AsyncMock(return_value={"ids": [["test-bangle-1"]]})
    return instance


@pytest.mark.asyncio
async def test_add_product(collection, product):
    result = await collection.add_product(product)

    assert result is True
    collection._add.assert_awaited_once()
    collection.embedding_agent.product_to_text.assert_awaited_once_with(product)
    collection.embedding_agent.create_embeddings_from_text.assert_awaited_once_with(
        "name: Grace Gold Bangle | category: Bangles"
    )


@pytest.mark.asyncio
async def test_add_products(collection, product):
    second_product = product.model_copy(
        update={"product_id": "test-earrings-1", "name": "Diamond Earrings"}
    )

    result = await collection.add_products([product, second_product])

    assert result == 2
    collection._add.assert_awaited_once()
    assert collection.embedding_agent.product_to_text.await_count == 2
    assert collection.embedding_agent.create_embeddings_from_text.await_count == 2


@pytest.mark.asyncio
async def test_upsert_products(collection, product):
    result = await collection.upsert_products([product])

    assert result == 1
    collection._upsert.assert_awaited_once()
    collection.embedding_agent.product_to_text.assert_awaited_once_with(product)
    collection.embedding_agent.create_embeddings_from_text.assert_awaited_once_with(
        "name: Grace Gold Bangle | category: Bangles"
    )


@pytest.mark.asyncio
async def test_empty_products_do_not_write(collection):
    assert await collection.add_products([]) == 0
    assert await collection.upsert_products([]) == 0

    collection._add.assert_not_awaited()
    collection._upsert.assert_not_awaited()
    collection.embedding_agent.product_to_text.assert_not_awaited()
    collection.embedding_agent.create_embeddings_from_text.assert_not_awaited()


@pytest.mark.asyncio
async def test_search_similar_products(collection):
    result = await collection.search_similar_products("gold bangle", limit=5)

    assert result == {"ids": [["test-bangle-1"]]}
    collection.embedding_agent.create_embeddings_from_text.assert_awaited_once_with(
        "gold bangle"
    )
    collection._query.assert_awaited_once()


@pytest.mark.asyncio
async def test_search_rejects_invalid_limit(collection):
    with pytest.raises(ValueError, match="limit must be positive"):
        await collection.search_similar_products("gold bangle", limit=0)

    collection._query.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_product_found(collection, product):
    collection._get.return_value = {
        "ids": [product.product_id],
        "metadatas": [
            {
                **product.model_dump(exclude_none=True),
                "gemstones": "[]",
                "styles": '["Bestsellers"]',
                "occasion": '["Modern"]',
            }
        ],
    }

    result = await collection.get_product(product.product_id)

    assert result is not None
    assert result.product_id == product.product_id
    assert result.name == product.name


@pytest.mark.asyncio
async def test_get_product_not_found(collection):
    collection._get.return_value = {"ids": [], "metadatas": []}

    assert await collection.get_product("missing-id") is None


@pytest.mark.asyncio
async def test_get_products(collection, product):
    collection._get.return_value = {
        "ids": [product.product_id],
        "metadatas": [
            {
                **product.model_dump(exclude_none=True),
                "gemstones": "[]",
                "styles": '["Bestsellers"]',
                "occasion": '["Modern"]',
            }
        ],
    }

    results = await collection.get_products(
        product_ids=[product.product_id],
        where={"category": "Bangles"},
        limit=10,
        offset=1,
    )

    assert len(results) == 1
    assert results[0].product_id == product.product_id
    collection._get.assert_awaited_once_with(
        "product_texts",
        ids=[product.product_id],
        where={"category": "Bangles"},
        limit=10,
        offset=1,
    )


@pytest.mark.asyncio
async def test_update_product(collection, product):
    collection.get_product = AsyncMock(return_value=product)

    result = await collection.update_product(
        product.product_id,
        {"price": 80000.0, "unknown_field": "ignored"},
    )

    assert result is True
    collection._update.assert_awaited_once()
    collection.embedding_agent.product_to_text.assert_awaited_once()
    collection.embedding_agent.create_embeddings_from_text.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_missing_product_returns_false(collection):
    collection.get_product = AsyncMock(return_value=None)

    result = await collection.update_product("missing-id", {"price": 1000})

    assert result is False
    collection._update.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_product(collection, product):
    collection.get_product = AsyncMock(return_value=product)

    result = await collection.delete_product(product.product_id)

    assert result is True
    collection._delete.assert_awaited_once_with(
        "product_texts", ids=[product.product_id]
    )


@pytest.mark.asyncio
async def test_delete_missing_product_returns_false(collection):
    collection.get_product = AsyncMock(return_value=None)

    assert await collection.delete_product("missing-id") is False
    collection._delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_products(collection):
    collection._get.return_value = {"ids": ["p1", "p2"]}

    result = await collection.delete_products(["p1", "p2", "missing"])

    assert result == 2
    collection._get.assert_awaited_once_with(
        "product_texts",
        ids=["p1", "p2", "missing"],
    )
    collection._delete.assert_awaited_once_with(
        "product_texts",
        ids=["p1", "p2"],
    )


@pytest.mark.asyncio
async def test_count_products(collection):
    assert await collection.count_products() == 3
    collection._count.assert_awaited_once_with("product_texts")


@pytest.mark.asyncio
async def test_prepare_rejects_duplicate_ids(collection, product):
    with pytest.raises(ValueError, match="duplicate product IDs"):
        await collection._prepare_products([product, product])

    collection.embedding_agent.product_to_text.assert_not_awaited()
    collection.embedding_agent.create_embeddings_from_text.assert_not_awaited()
