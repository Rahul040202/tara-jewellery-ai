"""Tests for ImageSearchService and the image search endpoint."""

from unittest.mock import AsyncMock, MagicMock

import pytest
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
    agent.load_image.return_value = "image"
    agent.create_embedding_from_image = AsyncMock(return_value=[0.1, 0.2])
    agent.classify = AsyncMock(return_value=(0.9, "rings"))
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
    assert [(p.product_id, p.similarity) for p in result.products] == [("ring-1", 0.95), ("ring-2", 0.81)]
    assert result.products[0].image_url.endswith("/images/rings/ring-1.jpg")
    service.images.search_by_embedding.assert_awaited_once_with(
        [0.1, 0.2], limit=3, where={"category": "rings"}
    )
    service.mongo.get_products_by_ids.assert_awaited_once_with(["ring-1", "ring-2"])


@pytest.mark.asyncio
async def test_search_without_category_has_no_filter(service):
    await service.search(b"img", min_similarity=0)
    assert service.images.search_by_embedding.await_args.kwargs["where"] is None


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
    assert response.json() == {"is_jewellery": True, "detected_category": None, "products": []}
    fake.search.assert_awaited_once_with(b"xx", limit=5, category="rings")
