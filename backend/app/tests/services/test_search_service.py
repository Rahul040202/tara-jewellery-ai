from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models.product import Product
from app.schemas.query_intent import QueryIntent
from app.services.search_service import search_products


def _clients(chroma_ids, named=None):
    chroma = AsyncMock()
    chroma.embedding_agent = MagicMock()
    chroma.embedding_agent.create_embeddings_from_text = AsyncMock(return_value=[0.1])
    chroma.search_by_embedding.return_value = {"ids": chroma_ids}
    mongo = AsyncMock()
    mongo.find_products_named_in.return_value = named or []
    mongo.get_products_by_ids.side_effect = lambda ids: [
        Product(product_id=product_id) for product_id in ids
    ]
    return chroma, mongo


def _patched(chroma, mongo):
    return (
        patch("app.services.search_service.ChromaDB", return_value=chroma),
        patch("app.services.search_service.MongoDB", return_value=mongo),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "chroma_ids, expected_ids",
    [
        ([["product-1", "product-2"]], ["product-1", "product-2"]),
        (["product-1", "product-2"], ["product-1", "product-2"]),
        ([[]], []),
        ([], []),
    ],
)
async def test_search_products_passes_flat_ids_to_mongo(chroma_ids, expected_ids):
    chroma, mongo = _clients(chroma_ids)
    chroma_patch, mongo_patch = _patched(chroma, mongo)

    with chroma_patch, mongo_patch:
        result = await search_products("gold bangle")

    assert [product.product_id for product in result] == expected_ids
    mongo.get_products_by_ids.assert_awaited_once_with(expected_ids)
    mongo.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_named_product_comes_first_with_same_category_neighbours():
    named = Product(product_id="bracelet-1", name="Delicate Charms Bracelet", category="Bracelets")
    chroma, mongo = _clients([["bracelet-1", "bracelet-2"]], named=[named])
    chroma_patch, mongo_patch = _patched(chroma, mongo)
    intent = QueryIntent(category="Bracelets", styles=["Delicate"])

    with chroma_patch, mongo_patch:
        result = await search_products(
            "Tell me more about the Delicate Charms Bracelet", intent=intent
        )

    assert [product.product_id for product in result] == ["bracelet-1", "bracelet-2"]
    # Inferred filters (styles "Delicate") are ignored; only the category is kept.
    assert chroma.search_by_embedding.await_args.kwargs["where"] == {
        "category": {"$eq": "Bracelets"}
    }


@pytest.mark.asyncio
async def test_soft_filters_are_relaxed_when_nothing_matches():
    chroma, mongo = _clients([])
    filtered_ids = {"ids": [[]]}
    relaxed_ids = {"ids": [["bracelet-9"]]}

    async def search(embedding, *, limit, where=None):
        if where == {"category": {"$eq": "Bracelets"}}:
            return relaxed_ids
        return filtered_ids

    chroma.search_by_embedding.side_effect = search
    chroma_patch, mongo_patch = _patched(chroma, mongo)
    intent = QueryIntent(category="Bracelets", styles=["Delicate"])

    with chroma_patch, mongo_patch:
        result = await search_products("delicate bracelet", intent=intent)

    assert [product.product_id for product in result] == ["bracelet-9"]


@pytest.mark.asyncio
async def test_precomputed_embedding_and_names_are_reused():
    chroma, mongo = _clients([["ring-1"]])
    chroma_patch, mongo_patch = _patched(chroma, mongo)

    with chroma_patch, mongo_patch:
        await search_products("rings", embedding=[0.5], named_products=[])

    chroma.embedding_agent.create_embeddings_from_text.assert_not_awaited()
    mongo.find_products_named_in.assert_not_awaited()
    assert chroma.search_by_embedding.await_args.args[0] == [0.5]
