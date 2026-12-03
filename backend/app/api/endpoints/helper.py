"""Shared product endpoint parsing and image helpers."""

import re
from io import BytesIO
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, UploadFile
from openpyxl import load_workbook

from app.constants.catalog import CATEGORIES
from app.core.config import settings
from app.models.product import Product
from app.schemas.product import ProductCreateRequest

IMAGE_ROOT = Path(settings.image_root)
IMAGE_EXTENSIONS = {".jpg"}
PRODUCT_CATEGORIES = {category.casefold() for category in CATEGORIES}


def prepare_product(product: ProductCreateRequest) -> ProductCreateRequest:
    validate_product_id(product.product_id)
    product.category = normalize_category(product.category)
    return product


def validate_product_id(product_id: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", product_id):
        raise HTTPException(status_code=422, detail="product_id may contain only letters, numbers, hyphens, and underscores")


def normalize_category(category: str | None) -> str:
    normalized = (category or "").strip().lower()
    if normalized not in PRODUCT_CATEGORIES:
        raise HTTPException(status_code=422, detail={"category": "Must be one of the supported product categories", "allowed": sorted(PRODUCT_CATEGORIES)})
    return normalized


async def save_product_image(product: Product, image: UploadFile) -> None:
    suffix = PurePosixPath(image.filename or "").suffix.lower()
    if suffix not in IMAGE_EXTENSIONS:
        raise HTTPException(status_code=422, detail="image must be a jpg file")
    filename = f"{product.product_id}{suffix}"
    destination = IMAGE_ROOT / normalize_category(product.category) / filename
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(await image.read())


def parse_import_workbook(contents: bytes) -> list[ProductCreateRequest]:
    try:
        sheet = load_workbook(BytesIO(contents), read_only=True, data_only=True).active
        rows = sheet.iter_rows(values_only=True)
        headers = [str(value).strip() if value is not None else "" for value in next(rows, ())]
        products = []
        for row in rows:
            values = {header: value for header, value in zip(headers, row) if header and value is not None}
            if not values:
                continue
            for field in ("gemstones", "styles", "occasion"):
                if isinstance(values.get(field), str):
                    values[field] = [item.strip() for item in values[field].split(",") if item.strip()]
            products.append(ProductCreateRequest.model_validate(values))
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Could not read product workbook") from exc
    if not products:
        raise HTTPException(status_code=422, detail="Excel contains no product rows")
    return products


def save_import_images(products: list[ProductCreateRequest], contents: bytes) -> None:
    try:
        archive = ZipFile(BytesIO(contents))
    except (BadZipFile, OSError) as exc:
        raise HTTPException(status_code=422, detail="images_zip must be a valid ZIP archive") from exc

    members = set(archive.namelist())

    for product in products:
        validate_product_id(product.product_id)
        category = normalize_category(product.category)

        filename = f"{product.product_id}.jpg"

        if filename not in members:
            raise HTTPException(
                status_code=422,
                detail=f"Missing image {filename} in ZIP archive",
            )

        destination = IMAGE_ROOT / category / filename
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(archive.read(filename))
