"""Rules every product must meet before it is stored."""

import re

from app.constants.catalog import CATEGORIES
from app.core.exceptions import InvalidInputError
from app.schemas.product import ProductCreateRequest

PRODUCT_CATEGORIES = {category.casefold() for category in CATEGORIES}
_PRODUCT_ID = re.compile(r"[A-Za-z0-9_-]+")


def validate_product_id(product_id: str) -> None:
    if not _PRODUCT_ID.fullmatch(product_id):
        raise InvalidInputError("product_id may contain only letters, numbers, hyphens, and underscores")


def normalize_category(category: str | None) -> str:
    normalized = (category or "").strip().lower()
    if normalized not in PRODUCT_CATEGORIES:
        raise InvalidInputError({
            "category": "Must be one of the supported product categories",
            "allowed": sorted(PRODUCT_CATEGORIES),
        })
    return normalized


def prepare_product(product: ProductCreateRequest) -> ProductCreateRequest:
    validate_product_id(product.product_id)
    product.category = normalize_category(product.category)
    return product
