"""Tests for the matching jewellery set feature."""

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from app.models.product import Product
from app.schemas.product import MatchingSetResponse
from app.services.image_search_service import ImageSearchService, _COMPLEMENTS


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _product(product_id: str, category: str, **attrs) -> Product:
    return Product(product_id=product_id, category=category, **attrs)


@pytest.fixture
def service():
    svc = ImageSearchService()
    svc.images = AsyncMock()
    svc.mongo = AsyncMock()
    svc.images.get_embeddings.return_value = (["nk-1"], np.array([[0.1, 0.2]]), {})
    svc.images.search_by_embedding.return_value = [
        ("er-1", 0.92), ("er-2", 0.85), ("bng-1", 0.80),
    ]
    svc.mongo.get_product.return_value = _product("nk-1", "Necklaces", metal_colours=["yellow"], look="traditional")
    svc.mongo.get_products_by_ids.side_effect = lambda ids: [
        _product(pid, "Earrings" if pid.startswith("er") else "Bangles") for pid in ids
    ]
    return svc


# ---------------------------------------------------------------------------
# _COMPLEMENTS
# ---------------------------------------------------------------------------

def test_all_categories_have_complements():
    for cat in ("necklaces", "earrings", "bangles", "rings", "bracelets", "pendants"):
        assert _COMPLEMENTS[cat], f"{cat} has no complements"


def test_complements_exclude_anchor():
    for anchor, comps in _COMPLEMENTS.items():
        for c in comps:
            assert c.lower() != anchor, f"{anchor} lists itself as a complement"


# ---------------------------------------------------------------------------
# matching_set — catalog path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_matching_set_returns_none_for_unknown_product(service):
    service.mongo.get_product.return_value = None
    result = await service.matching_set("unknown", categories=["Earrings"], limit=6)
    assert result is None


@pytest.mark.asyncio
async def test_matching_set_returns_available_categories_on_empty_request(service):
    result = await service.matching_set("nk-1", categories=[], limit=6)
    assert isinstance(result, MatchingSetResponse)
    assert result.available_categories == _COMPLEMENTS["necklaces"]
    assert result.groups == []


@pytest.mark.asyncio
async def test_matching_set_groups_by_requested_category(service):
    service.images.search_by_embedding.return_value = [("er-1", 0.92), ("er-2", 0.85)]
    service.mongo.get_products_by_ids.side_effect = lambda ids: [
        _product(pid, "Earrings") for pid in ids
    ]
    result = await service.matching_set("nk-1", categories=["Earrings"], limit=6)
    assert len(result.groups) == 1
    assert result.groups[0].category == "Earrings"
    assert all(p.product_id.startswith("er") for p in result.groups[0].products)


@pytest.mark.asyncio
async def test_matching_set_excludes_anchor_category(service):
    service.images.search_by_embedding.return_value = [("nk-2", 0.90), ("er-1", 0.85)]
    service.mongo.get_products_by_ids.side_effect = lambda ids: [
        _product(pid, "Necklaces" if pid.startswith("nk") else "Earrings") for pid in ids
    ]
    result = await service.matching_set("nk-1", categories=["Earrings"], limit=6)
    for group in result.groups:
        assert group.category != "Necklaces"


@pytest.mark.asyncio
async def test_matching_set_no_embedding_returns_empty_groups(service):
    service.images.get_embeddings.return_value = ([], np.array([]), {})
    result = await service.matching_set("nk-1", categories=["Earrings"], limit=6)
    assert result is not None
    assert result.groups == []


# ---------------------------------------------------------------------------
# Chat router
# ---------------------------------------------------------------------------

def test_matching_set_chat_route_with_focus():
    from app.schemas.chat import ChatContext
    from app.services.chat_router import route

    ctx = ChatContext(shown_ids=["p1", "p2"], focus_id="p1")
    decision = route("what goes with this", ctx)
    assert decision.kind == "matching_set"
    assert decision.product_ids == ["p1"]


def test_matching_set_chat_route_no_focus_no_shown():
    from app.schemas.chat import ChatContext
    from app.services.chat_router import route

    decision = route("what goes with this", ChatContext())
    assert decision.kind != "matching_set"


def test_matching_set_chat_route_complete_the_set():
    from app.schemas.chat import ChatContext
    from app.services.chat_router import route

    ctx = ChatContext(shown_ids=["p1"], focus_id="p1")
    decision = route("complete the set", ctx)
    assert decision.kind == "matching_set"


def test_matching_set_chat_route_no_reference_falls_through():
    from app.schemas.chat import ChatContext
    from app.services.chat_router import route

    # Two shown pieces and no focus — ambiguous; router cannot pick one
    ctx = ChatContext(shown_ids=["p1", "p2"])
    decision = route("complete the set", ctx)
    assert decision.kind != "matching_set"
