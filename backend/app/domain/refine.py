"""Cheaper, pricier, lighter or heavier than the pieces already shown."""

import statistics
from typing import Any

from app.domain.product import Product
from app.domain.query_intent import QueryIntent

# How far a refinement moves from the middle of what was shown
STEP = 0.2
LABELS = {"cheaper": "more affordable", "pricier": "more premium", "lighter": "lighter", "heavier": "bolder"}


def _middle(values: list[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    return statistics.median(present) if present else None


def refined(intent: QueryIntent, direction: str | None, shown: list[Product]) -> QueryIntent:
    """``intent`` with its price or weight bound moved past the middle of ``shown``."""
    price = _middle([product.price for product in shown])
    weight = _middle([product.weight_grams for product in shown])
    update: dict[str, Any] = {}
    if direction == "cheaper" and price:
        update = {"min_price": None, "max_price": round(price * (1 - STEP))}
    elif direction == "pricier" and price:
        update = {"min_price": round(price * (1 + STEP)), "max_price": None}
    elif direction == "lighter" and weight:
        update = {"min_weight": None, "max_weight": round(weight * (1 - STEP), 2)}
    elif direction == "heavier" and weight:
        update = {"min_weight": round(weight * (1 + STEP), 2), "max_weight": None}
    return intent.model_copy(update=update)
