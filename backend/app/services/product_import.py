"""Bulk import: an Excel workbook of products and a ZIP of their images."""

from io import BytesIO
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook

from app.core.exceptions import InvalidInputError
from app.db.image_store import ImageStore
from app.schemas.product import ProductCreateRequest
from app.services.product_validation import normalize_category, validate_product_id

# Workbook cells holding comma-separated lists
_LIST_FIELDS = ("gemstones", "styles", "occasion")


def parse_workbook(contents: bytes) -> list[ProductCreateRequest]:
    """One product per non-empty row; headers must match product field names."""
    try:
        sheet = load_workbook(BytesIO(contents), read_only=True, data_only=True).active
        rows = sheet.iter_rows(values_only=True)
        headers = [str(value).strip() if value is not None else "" for value in next(rows, ())]
        products = []
        for row in rows:
            values = {header: value for header, value in zip(headers, row) if header and value is not None}
            if not values:
                continue
            for field in _LIST_FIELDS:
                if isinstance(values.get(field), str):
                    values[field] = [item.strip() for item in values[field].split(",") if item.strip()]
            products.append(ProductCreateRequest.model_validate(values))
    except Exception as exc:
        raise InvalidInputError("Could not read product workbook") from exc
    if not products:
        raise InvalidInputError("Excel contains no product rows")
    return products


def save_images(products: list[ProductCreateRequest], contents: bytes, store: ImageStore) -> None:
    """Write {product_id}.jpg from the ZIP for every product, after checking all of them."""
    try:
        archive = ZipFile(BytesIO(contents))
    except (BadZipFile, OSError) as exc:
        raise InvalidInputError("images_zip must be a valid ZIP archive") from exc

    members = set(archive.namelist())
    planned = []
    for product in products:
        validate_product_id(product.product_id)
        category = normalize_category(product.category)
        filename = f"{product.product_id}.jpg"
        if filename not in members:
            raise InvalidInputError(f"Missing image {filename} in ZIP archive")
        planned.append((category, product.product_id, filename))

    for category, product_id, filename in planned:
        store.save(category, product_id, archive.read(filename))
