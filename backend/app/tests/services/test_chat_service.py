"""Unit tests for chat orchestration, small talk, and grounding."""

from unittest.mock import AsyncMock

import pytest

from app.llm.ollama_client import _ThinkStreamFilter, strip_thinking
from app.models.product import Product
from app.schemas.chat import ChatContext
from app.schemas.product import ImageMatch, SimilarProductsResponse
from app.schemas.query_intent import QueryIntent
from app.services import chat_service as chat_module
from app.services.search_service import SearchResult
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


async def _collect(message, history=None, context=None):
    return [
        event async for event in chat_module.chat_service.respond(message, history=history, context=context)
    ]


@pytest.mark.asyncio
async def test_greeting_skips_llm_and_search(monkeypatch):
    extract = AsyncMock()
    monkeypatch.setattr(chat_module, "extract_query_intent", extract)
    monkeypatch.setattr(chat_module, "search_service", AsyncMock())

    events = await _collect("Hello!")

    assert [event["type"] for event in events] == ["token", "done"]
    extract.assert_not_awaited()


def _search_mock(products, named=None):
    search = AsyncMock()
    search.embed_query.return_value = [0.1]
    search.find_named_products.return_value = named or []
    search.search.return_value = SearchResult(products)
    search.best_distance.return_value = 0.5
    return search


def _reply(text="Here are some.", check=None):
    async def reply(message, products, *, named_count=0, history=None, notes=None):
        if check:
            check(message=message, products=products, named_count=named_count, history=history, notes=notes)
        yield text
    return reply


@pytest.mark.asyncio
async def test_named_product_ignores_filters(monkeypatch):
    named = Product(product_id="b-1", name="Delicate Charms Bracelet")
    search = _search_mock([named], named=[named])
    monkeypatch.setattr(chat_module, "search_service", search)

    def check(named_count, **_):
        assert named_count == 1

    monkeypatch.setattr(chat_module, "stream_recommendation_reply", _reply("It is a delicate bracelet.", check))

    events = await _collect("Tell me more about the Delicate Charms Bracelet")

    recommendations = next(event for event in events if event["type"] == "recommendations")
    assert recommendations["products"][0]["product_id"] == "b-1"
    assert recommendations["filters"] == {}
    assert search.search.await_args.kwargs["named_products"] == [named]
    assert events[-2] == {"type": "token", "content": "It is a delicate bracelet."}


@pytest.mark.asyncio
async def test_follow_up_keeps_category_from_history(monkeypatch):
    search = _search_mock([Product(product_id="bangle-1", category="Bangles")])
    monkeypatch.setattr(chat_module, "search_service", search)

    def check(history, **_):
        assert history == ["show me gold bangles under 2 lakh"]

    monkeypatch.setattr(chat_module, "stream_recommendation_reply", _reply(check=check))

    events = await _collect("something for a wedding", ["show me gold bangles under 2 lakh"])

    intent = search.search.await_args.kwargs["intent"]
    assert intent == QueryIntent(category="Bangles", metal="Gold", max_price=200000)
    recommendations = next(event for event in events if event["type"] == "recommendations")
    assert recommendations["filters"]["category"] == "Bangles"
    assert recommendations["query"] == "something for a wedding"


@pytest.mark.asyncio
async def test_new_category_overrides_history(monkeypatch):
    search = _search_mock([])
    monkeypatch.setattr(chat_module, "search_service", search)
    monkeypatch.setattr(chat_module, "stream_recommendation_reply", _reply("Sure."))

    await _collect("now show me earrings", ["gold bangles for women"])

    intent = search.search.await_args.kwargs["intent"]
    assert intent == QueryIntent(category="Earrings", target_gender="Women", metal="Gold")


@pytest.mark.asyncio
async def test_context_filters_win_over_history(monkeypatch):
    search = _search_mock([])
    monkeypatch.setattr(chat_module, "search_service", search)
    monkeypatch.setattr(chat_module, "stream_recommendation_reply", _reply())
    context = ChatContext(filters={"category": "Rings", "max_price": 30000, "unknown": 1})

    await _collect("in rose gold", ["gold bangles for women"], context)

    intent = search.search.await_args.kwargs["intent"]
    assert intent == QueryIntent(category="Rings", max_price=30000, metal="Gold", metal_colours=["rose"])


@pytest.mark.asyncio
async def test_exclusion_and_any_budget_change_earlier_filters(monkeypatch):
    search = _search_mock([])
    monkeypatch.setattr(chat_module, "search_service", search)
    monkeypatch.setattr(chat_module, "stream_recommendation_reply", _reply())
    context = ChatContext(filters={"category": "Earrings", "gemstones": ["Diamond"], "max_price": 20000})

    await _collect("without diamonds, any budget", context=context)

    intent = search.search.await_args.kwargs["intent"]
    assert intent == QueryIntent(category="Earrings", exclude_gemstones=["Diamond"])


@pytest.mark.asyncio
async def test_product_cards_are_sent_before_the_reply_text(monkeypatch):
    monkeypatch.setattr(chat_module, "search_service", _search_mock([Product(product_id="r-1")]))

    async def reply(message, products, **_):
        yield "First"
        yield " words."

    monkeypatch.setattr(chat_module, "stream_recommendation_reply", reply)

    events = await _collect("diamond rings")

    assert [event["type"] for event in events] == [
        "status", "recommendations", "status", "token", "token", "done",
    ]


@pytest.mark.asyncio
async def test_failed_reply_falls_back_to_plain_text(monkeypatch):
    monkeypatch.setattr(chat_module, "search_service", _search_mock([Product(product_id="r-1")]))

    async def reply(message, products, **_):
        raise ConnectionError("ollama is down")
        yield

    monkeypatch.setattr(chat_module, "stream_recommendation_reply", reply)

    events = await _collect("diamond rings")

    assert events[-2] == {"type": "token", "content": "Here are 1 pieces that match."}
    assert events[-1] == {"type": "done"}


@pytest.mark.asyncio
async def test_relaxed_filters_are_noted_for_the_reply(monkeypatch):
    search = _search_mock([])
    search.search.return_value = SearchResult([Product(product_id="e-1")], relaxed=["stone"])
    monkeypatch.setattr(chat_module, "search_service", search)
    seen = {}
    monkeypatch.setattr(chat_module, "stream_recommendation_reply", _reply(check=lambda notes, **_: seen.update(notes=notes)))

    await _collect("tanzanite earrings")

    assert "stone relaxed" in seen["notes"][0]


@pytest.mark.asyncio
async def test_off_catalog_query_gets_no_cards(monkeypatch):
    search = _search_mock([Product(product_id="r-1")])
    search.best_distance.return_value = 0.95
    monkeypatch.setattr(chat_module, "search_service", search)

    events = await _collect("asdf qwerty")

    assert [event["type"] for event in events] == ["status", "token", "done"]
    assert events[1]["content"] == chat_module.NOT_FOUND_REPLY
    search.search.assert_not_awaited()


@pytest.mark.asyncio
async def test_unavailable_metal_shows_white_gold_with_a_note(monkeypatch):
    search = _search_mock([Product(product_id="e-1")])
    monkeypatch.setattr(chat_module, "search_service", search)
    monkeypatch.setattr(chat_module, "stream_recommendation_reply", _reply())

    events = await _collect("silver earrings")

    assert search.search.await_args.kwargs["intent"].metal_colours == ["white"]
    tokens = [event["content"] for event in events if event["type"] == "token"]
    assert "no silver here" in tokens[0] and "white gold" in tokens[0]


@pytest.mark.asyncio
async def test_unavailable_piece_alone_is_answered_without_search(monkeypatch):
    search = _search_mock([])
    monkeypatch.setattr(chat_module, "search_service", search)

    events = await _collect("do you have anklets?")

    assert "don't carry anklets" in events[0]["content"]
    search.search.assert_not_awaited()


@pytest.mark.asyncio
async def test_policy_question_is_deferred_without_cards(monkeypatch):
    search = _search_mock([])
    monkeypatch.setattr(chat_module, "search_service", search)

    events = await _collect("What is your return policy?")

    assert [event["type"] for event in events] == ["token", "done"]
    assert "store team" in events[0]["content"] and "returns" in events[0]["content"]
    search.search.assert_not_awaited()


@pytest.mark.asyncio
async def test_show_more_skips_pieces_already_shown(monkeypatch):
    search = _search_mock([Product(product_id="r-3")])
    monkeypatch.setattr(chat_module, "search_service", search)
    context = ChatContext(shown_ids=["r-1", "r-2"], filters={"category": "Rings"}, query="gold rings")

    events = await _collect("show me more", context=context)

    kwargs = search.search.await_args.kwargs
    assert search.search.await_args.args == ("gold rings",)
    assert kwargs["exclude_ids"] == ["r-1", "r-2"]
    assert kwargs["intent"] == QueryIntent(category="Rings")
    recommendations = next(event for event in events if event["type"] == "recommendations")
    assert recommendations["mode"] == "more"


@pytest.mark.asyncio
async def test_show_more_says_when_nothing_is_left(monkeypatch):
    monkeypatch.setattr(chat_module, "search_service", _search_mock([]))
    context = ChatContext(shown_ids=["r-1"], query="gold rings")

    events = await _collect("more", context=context)

    assert events[-2]["content"] == chat_module.NO_MORE_REPLY


@pytest.mark.asyncio
async def test_spec_question_about_a_shown_piece_is_answered_from_the_record(monkeypatch):
    piece = Product(product_id="r-2", name="Zen Ring", price=45210, weight_grams=3.2, metal_purity="18K", metal="Gold",
                    metal_colours=["rose"])
    search = _search_mock([])
    search.get_products.return_value = [piece]
    monkeypatch.setattr(chat_module, "search_service", search)
    context = ChatContext(shown_ids=["r-1", "r-2"])

    events = await _collect("how much does the second one weigh and is it 18k?", context=context)

    search.get_products.assert_awaited_once_with(["r-2"])
    assert events[0] == {"type": "focus", "product_id": "r-2"}
    assert events[1]["content"] == "**Zen Ring**: It weighs 3.2 g; it's made in 18K rose gold."


@pytest.mark.asyncio
async def test_question_about_it_uses_the_piece_last_opened(monkeypatch):
    piece = Product(product_id="r-9", name="Zen Ring", price=45210)
    search = _search_mock([])
    search.get_products.return_value = [piece]
    monkeypatch.setattr(chat_module, "search_service", search)

    events = await _collect("what's the price of this one?", context=ChatContext(shown_ids=["r-1", "r-2"], focus_id="r-9"))

    assert events[1]["content"] == "**Zen Ring**: It's priced at ₹45,210."


@pytest.mark.asyncio
async def test_compare_falls_back_to_facts_when_the_model_fails(monkeypatch):
    pieces = [Product(product_id="a", name="A", price=1000), Product(product_id="b", name="B", price=2000)]
    search = _search_mock([])
    search.get_products.return_value = pieces
    monkeypatch.setattr(chat_module, "search_service", search)

    async def broken(message, products):
        raise TimeoutError
        yield

    monkeypatch.setattr(chat_module, "stream_product_answer", broken)

    events = await _collect("compare the first and second", context=ChatContext(shown_ids=["a", "b", "c"]))

    search.get_products.assert_awaited_once_with(["a", "b"])
    text = events[-2]["content"]
    assert "**A**: It's priced at ₹1,000" in text and "**B**: It's priced at ₹2,000" in text


@pytest.mark.asyncio
async def test_cheaper_lowers_the_budget_below_what_was_shown(monkeypatch):
    shown = [Product(product_id=str(i), price=price) for i, price in enumerate((40000, 50000, 60000))]
    search = _search_mock([Product(product_id="x", price=30000)])
    search.get_products.return_value = shown
    monkeypatch.setattr(chat_module, "search_service", search)
    monkeypatch.setattr(chat_module, "stream_recommendation_reply", _reply())
    context = ChatContext(shown_ids=["0", "1", "2"], filters={"category": "Rings", "min_price": 30000}, query="rings")

    events = await _collect("Show me more affordable options", context=context)

    intent = search.search.await_args.kwargs["intent"]
    assert intent.category == "Rings" and intent.min_price is None and intent.max_price == 40000
    recommendations = next(event for event in events if event["type"] == "recommendations")
    assert recommendations["filters"]["max_price"] == 40000


@pytest.mark.asyncio
async def test_similar_to_a_shown_piece_uses_image_search(monkeypatch):
    search = _search_mock([])
    search.get_products.return_value = [Product(product_id="n-2", name="Zen Necklace")]
    monkeypatch.setattr(chat_module, "search_service", search)
    images = AsyncMock()
    images.similar.return_value = SimilarProductsResponse(
        product_id="n-2", products=[ImageMatch(product_id="n-7", similarity=0.9)]
    )
    monkeypatch.setattr(chat_module, "image_search_service", images)

    events = await _collect("more like the second one", context=ChatContext(shown_ids=["n-1", "n-2"]))

    images.similar.assert_awaited_once_with("n-2", limit=10)
    recommendations = next(event for event in events if event["type"] == "recommendations")
    assert recommendations["mode"] == "similar"
    assert [p["product_id"] for p in recommendations["products"]] == ["n-7"]


@pytest.mark.asyncio
async def test_similar_with_focus_id_uses_image_search(monkeypatch):
    """'show me similar ones' with focus_id routes to image similarity."""
    search = _search_mock([])
    search.get_products.return_value = [Product(product_id="n-5", name="Gold Necklace")]
    monkeypatch.setattr(chat_module, "search_service", search)
    images = AsyncMock()
    images.similar.return_value = SimilarProductsResponse(
        product_id="n-5", products=[ImageMatch(product_id="n-9", similarity=0.85)]
    )
    monkeypatch.setattr(chat_module, "image_search_service", images)

    events = await _collect("show me similar ones", context=ChatContext(shown_ids=["n-5"], focus_id="n-5"))

    images.similar.assert_awaited_once_with("n-5", limit=10)
    recommendations = next(event for event in events if event["type"] == "recommendations")
    assert recommendations["mode"] == "similar"


@pytest.mark.asyncio
async def test_general_question_is_answered_without_cards(monkeypatch):
    search = _search_mock([])
    monkeypatch.setattr(chat_module, "search_service", search)

    async def answer(message, history):
        yield "Long earrings balance a round face."

    monkeypatch.setattr(chat_module, "stream_general_answer", answer)

    events = await _collect("what suits a round face?")

    assert [event["type"] for event in events] == ["status", "token", "done"]
    search.search.assert_not_awaited()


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
    search.search.assert_not_awaited()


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
