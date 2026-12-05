"""Simple tests for the product service operations."""

from unittest.mock import AsyncMock

import pytest

from app.db.image_store import ImageStore
from app.domain.product import Product
from app.services.product_service import ProductService


@pytest.fixture
def product() -> Product:
    return Product(product_id="ring-1001", name="Gold Ring", category="Rings")


@pytest.fixture
def service():
    mongo = AsyncMock()
    chroma = AsyncMock()
    return ProductService(mongo=mongo, chroma=chroma), mongo, chroma


@pytest.mark.asyncio
async def test_add_product(product, service):
    product_service, mongo, chroma = service

    result = await product_service.create_product(product)

    assert result.product_id == product.product_id
    assert result.image_url == "/images/rings/ring-1001.jpg"
    mongo.insert_product.assert_awaited_once()
    chroma.upsert_product.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_product(product, service):
    product_service, mongo, chroma = service
    updated_product = product.model_copy(update={"name": "New Ring"})
    mongo.update_product.return_value = True
    mongo.get_product.return_value = updated_product

    result = await product_service.update_product(product.product_id, {"name": "New Ring"})

    assert result.name == "New Ring"
    mongo.update_product.assert_awaited_once_with(product.product_id, {"name": "New Ring"})
    chroma.upsert_product.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_product(product, service, tmp_path):
    product_service, mongo, chroma = service
    product_service.image_files = ImageStore(tmp_path)
    image_path = tmp_path / "rings" / f"{product.product_id}.jpg"
    image_path.parent.mkdir()
    image_path.touch()
    mongo.get_products_by_ids.return_value = [product]
    mongo.delete_products.return_value = 1

    deleted, product_ids = await product_service.delete_products([product.product_id])

    assert deleted == 1
    assert product_ids == [product.product_id]
    assert not image_path.exists()
    chroma.delete_products.assert_awaited_once()


@pytest.mark.asyncio
async def test_list_products(product, service):
    product_service, mongo, _ = service
    mongo.get_products.return_value = [product]

    result = await product_service.list_products(limit=10)

    assert [item.product_id for item in result] == [product.product_id]
    mongo.get_products.assert_awaited_once_with(limit=10)


@pytest.mark.asyncio
async def test_import_products(product, service):
    product_service, mongo, chroma = service

    result = await product_service.create_products([product])

    assert [item.product_id for item in result] == [product.product_id]
    mongo.upsert_products.assert_awaited_once()
    chroma.upsert_products.assert_awaited_once()
