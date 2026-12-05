"""Tests for rule-based intent extraction."""

import pytest

from app.domain.intent_rules import extract_rule_intent


@pytest.mark.parametrize("query", ["gold earrings", "gold ear rings", "gold ear-rings", "gold Ear-Ring"])
def test_earring_spellings_are_earrings_not_rings(query):
    intent = extract_rule_intent(query)
    assert intent.category == "Earrings"
    assert intent.categories == []


def test_rings_and_earrings_together():
    assert extract_rule_intent("rings and ear-rings").categories == ["Earrings", "Rings"]


def test_watch_band_is_not_a_ring():
    intent = extract_rule_intent("do you sell watch bands?")
    assert intent.unavailable == ["watches"]
    assert intent.category is None
