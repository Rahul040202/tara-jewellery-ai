"""Rules every product must meet before it is stored."""

import re

from app.constants.catalog import CATEGORIES
from app.core.exceptions import InvalidInputError
from app.schemas.product import ProductCreateRequest

PRODUCT_CATEGORIES = {category.casefold() for category in CATEGORIES}
_CANONICAL = {category.casefold(): category for category in CATEGORIES}
_PRODUCT_ID = re.compile(r"[A-Za-z0-9_-]+")


def validate_product_id(product_id: str) -> None:
    if not _PRODUCT_ID.fullmatch(product_id):
        raise InvalidInputError("product_id may contain only letters, numbers, hyphens, and underscores")


def normalize_category(category: str | None) -> str:
    """Lowercase form, as used for image folders and the image index."""
    return canonical_category(category).casefold()


def canonical_category(category: str | None) -> str:
    """The catalog's spelling, e.g. "rings" → "Rings", as stored in Mongo."""
    canonical = _CANONICAL.get((category or "").strip().casefold())
    if canonical is None:
        raise InvalidInputError({
            "category": "Must be one of the supported product categories",
            "allowed": sorted(PRODUCT_CATEGORIES),
        })
    return canonical


def prepare_product(product: ProductCreateRequest) -> ProductCreateRequest:
    validate_product_id(product.product_id)
    product.category = canonical_category(product.category)
    return product
