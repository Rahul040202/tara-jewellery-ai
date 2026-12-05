"""Tests for ImageSearchService and the image search endpoint."""

from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest
from PIL import Image
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.endpoints import search as search_endpoint
from app.models.product import Product
from app.schemas.product import ImageSearchResponse
from app.services.image_search_service import ImageSearchService


@pytest.fixture
def service():
    instance = ImageSearchService()
    instance.images = AsyncMock()
    instance.mongo = AsyncMock()
    agent = instance.images.embedding_agent = MagicMock()
    agent.load_image.return_value = Image.new("RGB", (40, 40), "white")
    agent.create_embeddings_from_images = AsyncMock(side_effect=lambda images: [[0.1, 0.2]] * len(images))
    agent.classify = AsyncMock(return_value=(0.9, "rings"))
    agent.category_scores = AsyncMock(return_value={"rings": 0.9, "earrings": 0.1})
    agent.zero_shot = AsyncMock(return_value=np.array([[0.5, 0.5]]))
    instance.images.search_by_embedding.return_value = [
        ("ring-1", 0.95),
        ("ring-2", 0.81),
        ("ring-3", 0.40),
    ]
    instance.mongo.get_products_by_ids.side_effect = lambda ids: [
        Product(product_id=product_id, category="Rings") for product_id in ids
    ]
    return instance


@pytest.mark.asyncio
async def test_search_keeps_rank_and_drops_weak_matches(service):
    result = await service.search(b"img", limit=3, category="Rings", min_similarity=0.5)

    assert result.is_jewellery is True
    assert result.detected_category == "rings"
    assert result.applied_category == "rings"
    assert [(p.product_id, p.similarity) for p in result.products] == [("ring-1", 0.95), ("ring-2", 0.81)]
    assert result.products[0].image_url.endswith("/images/rings/ring-1.jpg")
    service.images.search_by_embedding.assert_awaited_once_with(
        [0.1, 0.2], limit=60, where={"category": "rings"}
    )
    service.mongo.get_products_by_ids.assert_awaited_once_with(["ring-1", "ring-2"])


@pytest.mark.asyncio
async def test_search_limits_to_a_confident_detected_category(service):
    result = await service.search(b"img", min_similarity=0)
    assert result.applied_category == "rings"
    assert service.images.search_by_embedding.await_args.kwargs["where"] == {"category": "rings"}


@pytest.mark.asyncio
async def test_search_unsure_category_has_no_filter(service):
    service.images.embedding_agent.category_scores.return_value = {"rings": 0.4, "bangles": 0.35}
    result = await service.search(b"img", min_similarity=0)
    assert result.applied_category is None
    assert service.images.search_by_embedding.await_args.kwargs["where"] is None


@pytest.mark.asyncio
async def test_search_all_categories_has_no_filter(service):
    await service.search(b"img", category="all", min_similarity=0)
    assert service.images.search_by_embedding.await_args.kwargs["where"] is None


@pytest.mark.asyncio
async def test_search_reranks_by_metal_colour(service, monkeypatch):
    from app.services import image_search_service as module

    monkeypatch.setattr(module, "colours_from_cutout", lambda cutout: {"metal_colours": ["rose"], "stone_colours": []})
    service.images.search_by_embedding.return_value = [("yellow", 0.90), ("rose", 0.88)]
    service.mongo.get_products_by_ids.side_effect = lambda ids: [
        Product(product_id=pid, category="Rings", metal_colours=[pid]) for pid in ids
    ]

    result = await service.search(b"img", min_similarity=0)

    assert [p.product_id for p in result.products] == ["rose", "yellow"]
    assert result.attributes == {"metal_colours": ["rose"]}


@pytest.mark.asyncio
async def test_search_groups_another_piece_in_the_photo(service, monkeypatch):
    from app.services import image_search_service as module

    monkeypatch.setattr(module, "pieces", lambda cutout: ["necklace", "earrings"])
    service.images.embedding_agent.classify.return_value = (0.9, "necklaces")
    service.images.embedding_agent.category_scores.side_effect = [
        {"necklaces": 0.9},
        {"necklaces": 0.95},
        {"earrings": 0.8},
    ]

    result = await service.search(b"img", min_similarity=0)

    assert [group.category for group in result.groups] == ["earrings"]
    assert service.images.search_by_embedding.await_args.kwargs["where"] == {"category": "earrings"}


@pytest.mark.asyncio
async def test_non_jewellery_upload_skips_search(service):
    service.images.embedding_agent.classify.return_value = (0.1, "rings")

    result = await service.search(b"img")

    assert result == ImageSearchResponse(is_jewellery=False, products=[])
    service.images.search_by_embedding.assert_not_awaited()


@pytest.mark.asyncio
async def test_unreadable_image_raises_value_error(service):
    service.images.embedding_agent.load_image.side_effect = ValueError("Could not read image")
    with pytest.raises(ValueError):
        await service.search(b"bad")


@pytest.mark.asyncio
async def test_similar_uses_the_stored_vector_and_skips_the_product(service):
    service.mongo.get_product.return_value = Product(product_id="ring-1", category="Rings")
    service.images.get_embeddings.return_value = (["ring-1"], np.array([[0.3, 0.4]]), [{}])

    result = await service.similar("ring-1", limit=5)

    assert [p.product_id for p in result.products] == ["ring-2"]
    service.images.search_by_embedding.assert_awaited_once_with(
        [0.3, 0.4], limit=61, where={"category": "rings"}
    )


@pytest.mark.asyncio
async def test_similar_unknown_product_is_none(service):
    service.mongo.get_product.return_value = None
    assert await service.similar("missing") is None


@pytest.fixture
def client(monkeypatch):
    fake = AsyncMock()
    fake.search.return_value = ImageSearchResponse(is_jewellery=True, products=[])
    monkeypatch.setattr(search_endpoint, "image_search_service", fake)
    app = FastAPI()
    app.include_router(search_endpoint.router)
    return TestClient(app), fake


def test_endpoint_rejects_non_image(client):
    test_client, fake = client
    response = test_client.post("/search/image", files={"image": ("a.txt", b"hi", "text/plain")})
    assert response.status_code == 415
    fake.search.assert_not_awaited()


def test_endpoint_accepts_heic_by_name(client):
    test_client, fake = client
    response = test_client.post(
        "/search/image", files={"image": ("IMG_0001.HEIC", b"xx", "application/octet-stream")}
    )
    assert response.status_code == 200
    fake.search.assert_awaited_once()


def test_endpoint_rejects_large_image(client, monkeypatch):
    test_client, _ = client
    monkeypatch.setattr(search_endpoint, "MAX_IMAGE_BYTES", 4)
    response = test_client.post("/search/image", files={"image": ("a.jpg", b"12345", "image/jpeg")})
    assert response.status_code == 413


def test_endpoint_maps_unreadable_image_to_422(client):
    test_client, fake = client
    fake.search.side_effect = ValueError("Could not read image")
    response = test_client.post("/search/image", files={"image": ("a.jpg", b"xx", "image/jpeg")})
    assert response.status_code == 422


def test_endpoint_passes_limit_and_category(client):
    test_client, fake = client
    response = test_client.post(
        "/search/image",
        files={"image": ("a.jpg", b"xx", "image/jpeg")},
        data={"limit": "5", "category": "Rings"},
    )
    assert response.status_code == 200
    assert response.json()["products"] == []
    fake.search.assert_awaited_once_with(b"xx", limit=5, category="rings")


def test_endpoint_passes_all_categories(client):
    test_client, fake = client
    test_client.post("/search/image", files={"image": ("a.jpg", b"xx", "image/jpeg")}, data={"category": "All"})
    fake.search.assert_awaited_once_with(b"xx", limit=12, category="all")


def test_similar_endpoint_404_for_unknown_product(client):
    test_client, fake = client
    fake.similar.return_value = None
    assert test_client.get("/search/similar/missing").status_code == 404
