"""Unit tests for chat orchestration, small talk, and grounding."""

from unittest.mock import AsyncMock

import pytest

from app.llm.ollama_client import _ThinkStreamFilter, strip_thinking
from app.models.product import Product
from app.schemas.query_intent import QueryIntent
from app.services import chat_service as chat_module
from app.services.small_talk import small_talk_reply


@pytest.mark.parametrize(
    "message",
    ["hi", "Hello!", "hey there", "Hiii 👋", "good morning", "hi, how are you?",
     "thanks", "Thank you so much!", "bye", "who are you?", "what can you do", "ok"],
)
def test_small_talk_is_detected(message):
    assert small_talk_reply(message)


@pytest.mark.parametrize(
    "message",
    ["hi, show me gold rings", "Tell me more about the Delicate Charms Bracelet",
     "help me find a necklace", "thanks, any diamond earrings?", "rings", "no"],
)
def test_product_requests_are_not_small_talk(message):
    assert small_talk_reply(message) is None


def test_small_talk_reply_matches_intent():
    assert "welcome" in small_talk_reply("thanks!").lower()
    assert "assistant" in small_talk_reply("what can you do?").lower()


def _run_filter(chunks):
    stream_filter = _ThinkStreamFilter()
    output = "".join(stream_filter.feed(chunk) for chunk in chunks)
    return output + stream_filter.flush()


def test_stream_filter_drops_leading_think_block():
    assert _run_filter(["<thi", "nk>reasoning", " more</th", "ink>\n\nHello!", " Hi"]) == "Hello! Hi"


def test_stream_filter_passes_plain_text_through():
    assert _run_filter(["Hello", " there", " <b>"]) == "Hello there <b>"


def test_strip_thinking_handles_missing_open_tag():
    leaked = "Okay, the user is asking...\n</think>\n\nI don't see that piece."
    assert strip_thinking(leaked) == "I don't see that piece."
    assert strip_thinking("  plain  ") == "plain"


def test_grounding_drops_hallucinated_filters():
    hallucinated = QueryIntent(
        category="Bracelets", target_gender="Women", metal="Gold", metal_purity="22K",
        gemstones=["Diamond"], styles=["Delicate"], occasion=["Everyday"],
        min_price=1500, max_price=2500,
    )
    grounded = hallucinated.grounded_in("Tell me more about the Delicate Charms Bracelet")
    assert grounded == QueryIntent(category="Bracelets", styles=["Delicate"])


def test_grounding_keeps_supported_filters():
    intent = QueryIntent(
        category="Earrings", target_gender="Women", metal="Gold", metal_purity="9K",
        gemstones=["Diamond"], min_price=0, max_price=25000,
    )
    assert intent.grounded_in("9k gold diamond earrings for my wife below 25K") == intent.model_copy(
        update={"min_price": None}
    )


def test_grounding_does_not_treat_earrings_as_rings():
    assert QueryIntent(category="Rings").grounded_in("diamond earrings").category is None


async def _collect(message, history=None):
    return [
        event async for event in chat_module.chat_service.respond(message, history=history)
    ]


@pytest.mark.asyncio
async def test_greeting_skips_llm_and_search(monkeypatch):
    extract = AsyncMock()
    monkeypatch.setattr(chat_module, "extract_query_intent", extract)
    monkeypatch.setattr(chat_module, "search_service", AsyncMock())

    events = await _collect("Hello!")

    assert [event["type"] for event in events] == ["token", "done"]
    extract.assert_not_awaited()


@pytest.mark.asyncio
async def test_named_product_skips_intent_extraction(monkeypatch):
    named = Product(product_id="b-1", name="Delicate Charms Bracelet")
    search = AsyncMock()
    search.embed_query.return_value = [0.1]
    search.find_named_products.return_value = [named]
    search.search_products.return_value = [named]
    monkeypatch.setattr(chat_module, "search_service", search)
    monkeypatch.setattr(chat_module, "extract_query_intent", AsyncMock(return_value=QueryIntent()))

    async def reply(message, products, *, named_count, history):
        assert named_count == 1
        yield "It is a delicate bracelet."

    monkeypatch.setattr(chat_module, "stream_recommendation_reply", reply)

    events = await _collect("Tell me more about the Delicate Charms Bracelet")

    recommendations = next(event for event in events if event["type"] == "recommendations")
    assert recommendations["products"][0]["product_id"] == "b-1"
    assert search.search_products.await_args.kwargs["intent"] is None
    assert events[-2] == {"type": "token", "content": "It is a delicate bracelet."}


def _search_mock(products):
    search = AsyncMock()
    search.embed_query.return_value = [0.1]
    search.find_named_products.return_value = []
    search.search_products.return_value = products
    return search


@pytest.mark.asyncio
async def test_follow_up_keeps_category_from_history(monkeypatch):
    search = _search_mock([Product(product_id="bangle-1", category="Bangles")])
    monkeypatch.setattr(chat_module, "search_service", search)

    async def reply(message, products, *, named_count, history):
        assert history == ["show me gold bangles under 2 lakh"]
        yield "Here are some."

    monkeypatch.setattr(chat_module, "stream_recommendation_reply", reply)

    events = await _collect("something for a wedding", ["show me gold bangles under 2 lakh"])

    intent = search.search_products.await_args.kwargs["intent"]
    assert intent == QueryIntent(category="Bangles", metal="Gold", max_price=200000)
    recommendations = next(event for event in events if event["type"] == "recommendations")
    assert recommendations["filters"]["category"] == "Bangles"


@pytest.mark.asyncio
async def test_new_category_overrides_history(monkeypatch):
    search = _search_mock([])
    monkeypatch.setattr(chat_module, "search_service", search)

    async def reply(message, products, *, named_count, history):
        yield "Sure."

    monkeypatch.setattr(chat_module, "stream_recommendation_reply", reply)

    await _collect("now show me earrings", ["gold bangles for women"])

    intent = search.search_products.await_args.kwargs["intent"]
    assert intent == QueryIntent(category="Earrings", target_gender="Women", metal="Gold")


@pytest.mark.asyncio
async def test_product_cards_are_sent_before_the_reply_text(monkeypatch):
    monkeypatch.setattr(chat_module, "search_service", _search_mock([Product(product_id="r-1")]))

    async def reply(message, products, *, named_count, history):
        yield "First"
        yield " words."

    monkeypatch.setattr(chat_module, "stream_recommendation_reply", reply)

    events = await _collect("diamond rings")

    assert [event["type"] for event in events] == [
        "status", "recommendations", "status", "token", "token", "done",
    ]


@pytest.mark.asyncio
async def test_catalog_overview_lists_categories_and_asks_follow_up(monkeypatch):
    search = _search_mock([])
    search.catalog_overview.return_value = [
        {"category": "Rings", "count": 1042, "min_price": 10107, "max_price": 1317822,
         "samples": [Product(product_id="r-1"), Product(product_id="r-2")]},
        {"category": "Bangles", "count": 227, "min_price": 35879, "max_price": 1474611,
         "samples": [Product(product_id="b-1")]},
    ]
    monkeypatch.setattr(chat_module, "search_service", search)
    extract = AsyncMock()
    monkeypatch.setattr(chat_module, "extract_query_intent", extract)

    events = await _collect("What products do you have?")

    assert [event["type"] for event in events] == ["status", "recommendations", "token", "done"]
    assert [p["product_id"] for p in events[1]["products"]] == ["r-1", "r-2", "b-1"]
    text = events[2]["content"]
    assert "1,269 pieces across 2 categories" in text
    assert "- **Rings**: 1,042 pieces, from ₹10,107" in text
    assert text.rstrip().endswith("narrow it down.") and "?" in text
    extract.assert_not_awaited()
    search.search_products.assert_not_awaited()


@pytest.mark.parametrize(
    "message",
    ["what products do you have", "What do you sell?", "show me everything",
     "what's in your collection", "what kind of jewellery do you have", "hi, show me your catalogue"],
)
def test_overview_requests_are_detected(message):
    from app.services.catalog_overview import is_catalog_overview_request
    assert is_catalog_overview_request(message)


@pytest.mark.parametrize(
    "message",
    ["what do you have for a wedding", "what else do you have", "show me gold bangles", "do you have rings"],
)
def test_specific_requests_are_not_overview(message):
    from app.services.catalog_overview import is_catalog_overview_request
    assert not is_catalog_overview_request(message)
