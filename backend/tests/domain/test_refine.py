"""Tests for refining results relative to the pieces shown."""

import pytest

from app.domain.product import Product
from app.domain.query_intent import QueryIntent
from app.domain.refine import refined

SHOWN = [
    Product(product_id="a", price=10000, weight_grams=4.0),
    Product(product_id="b", price=20000, weight_grams=6.0),
    Product(product_id="c", price=30000, weight_grams=None),
]


@pytest.mark.parametrize("direction, expected", [
    ("cheaper", {"min_price": None, "max_price": 16000}),
    ("pricier", {"min_price": 24000, "max_price": None}),
    ("lighter", {"min_weight": None, "max_weight": 4.0}),
    ("heavier", {"min_weight": 6.0, "max_weight": None}),
])
def test_moves_past_the_middle_of_what_was_shown(direction, expected):
    intent = refined(QueryIntent(category="Rings", min_price=5000), direction, SHOWN)
    assert intent.category == "Rings"
    for field, value in expected.items():
        assert getattr(intent, field) == value


def test_nothing_to_measure_keeps_the_intent():
    intent = QueryIntent(category="Rings")
    assert refined(intent, "cheaper", [Product(product_id="x")]) == intent
