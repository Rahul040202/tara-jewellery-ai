"""Tests for product validation, image storage and bulk import."""

from io import BytesIO
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.core.exceptions import InvalidInputError
from app.db.image_store import ImageStore
from app.domain.product_validation import (
    canonical_category,
    normalize_category,
    prepare_product,
    validate_product_id,
)
from app.schemas.product import ProductCreateRequest
from app.services.product_import import parse_workbook, save_images


def workbook(rows) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def zip_of(*names) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, b"jpeg-bytes")
    return buffer.getvalue()


def product(product_id="ring-1", category="Rings"):
    return ProductCreateRequest(product_id=product_id, category=category)


@pytest.mark.parametrize("product_id", ["ring 1", "../etc", "ring/1", ""])
def test_rejects_unsafe_product_ids(product_id):
    with pytest.raises(InvalidInputError):
        validate_product_id(product_id)


def test_normalizes_category_and_lists_allowed_values():
    assert normalize_category("  Rings ") == "rings"
    with pytest.raises(InvalidInputError) as error:
        normalize_category("anklets")
    assert "rings" in error.value.detail["allowed"]


def test_canonical_category_matches_the_catalog_spelling():
    assert canonical_category(" rINGS ") == "Rings"
    with pytest.raises(InvalidInputError):
        canonical_category("anklets")


def test_prepare_product_stores_the_catalog_spelling():
    assert prepare_product(product(category="earrings")).category == "Earrings"


def test_image_store_paths_and_round_trip(tmp_path):
    store = ImageStore(tmp_path)
    path = store.save("Rings", "ring-1", b"data")

    assert path == tmp_path / "rings" / "ring-1.jpg"
    assert path.read_bytes() == b"data"
    store.delete("Rings", "ring-1")
    assert not path.exists()
    with pytest.raises(ValueError):
        store.path("rings", "../secret")


def test_parse_workbook_splits_list_cells_and_skips_blank_rows():
    contents = workbook([
        ["product_id", "category", "gemstones", "price"],
        ["ring-1", "Rings", "Diamond, Stone", 1000],
        [None, None, None, None],
    ])

    products = parse_workbook(contents)

    assert [p.product_id for p in products] == ["ring-1"]
    assert products[0].gemstones == ["Diamond", "Stone"]


@pytest.mark.parametrize("contents, message", [
    (b"not a workbook", "Could not read product workbook"),
    (workbook([["product_id", "category"]]), "Excel contains no product rows"),
])
def test_parse_workbook_errors(contents, message):
    with pytest.raises(InvalidInputError, match=message):
        parse_workbook(contents)


def test_save_images_writes_each_product_image(tmp_path):
    save_images([product("ring-1"), product("ring-2")], zip_of("ring-1.jpg", "ring-2.jpg"), ImageStore(tmp_path))

    assert (tmp_path / "rings" / "ring-1.jpg").exists()
    assert (tmp_path / "rings" / "ring-2.jpg").exists()


def test_save_images_writes_nothing_when_one_is_missing(tmp_path):
    with pytest.raises(InvalidInputError, match="Missing image ring-2.jpg"):
        save_images([product("ring-1"), product("ring-2")], zip_of("ring-1.jpg"), ImageStore(tmp_path))

    assert not (tmp_path / "rings").exists()


def test_save_images_rejects_a_non_zip(tmp_path):
    with pytest.raises(InvalidInputError, match="valid ZIP"):
        save_images([product()], b"nope", ImageStore(tmp_path))


def test_invalid_input_becomes_422():
    from unittest.mock import AsyncMock

    from app.api import deps
    from app.main import app

    app.dependency_overrides[deps._products] = lambda: AsyncMock()
    client = TestClient(app)
    response = client.post(
        "/api/products/add",
        data={"product_id": "bad id", "category": "Rings"},
        files={"image": ("ring.jpg", b"x", "image/jpeg")},
    )

    app.dependency_overrides.clear()
    assert response.status_code == 422
    assert "product_id may contain only" in response.json()["detail"]


def test_product_list_category_filter_ignores_case():
    from unittest.mock import AsyncMock

    from app.api import deps
    from app.main import app

    catalog = AsyncMock()
    catalog.list_products.return_value = []
    app.dependency_overrides[deps._products] = lambda: catalog
    client = TestClient(app)
    ok = client.get("/api/products", params={"category": "rings"})
    unknown = client.get("/api/products", params={"category": "anklets"})

    app.dependency_overrides.clear()
    assert ok.status_code == 200
    assert catalog.list_products.await_args.kwargs["category"] == "Rings"
    assert unknown.status_code == 422
