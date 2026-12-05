"""Chat response service and SSE event preparation."""

import asyncio
import json
import logging
import re
import statistics
from collections.abc import AsyncIterator
from typing import Any

from app.agents.intent_extraction_agent import conversation_intent, extract_query_intent
from app.agents.sales_agent import (
    stream_general_answer,
    stream_product_answer,
    stream_recommendation_reply,
)
from app.constants.chat_patterns import SHOPPING_WORDS
from app.constants.intent_patterns import UNAVAILABLE_METALS
from app.core.config import settings
from app.models.product import Product
from app.schemas.chat import ChatContext
from app.schemas.query_intent import QueryIntent
from app.services.catalog_overview import format_inr, overview_reply
from app.services.chat_router import Route, route
from app.services.image_search_service import image_search_service
from app.services.search_service import search_service
from app.services.small_talk import normalize

logger = logging.getLogger(__name__)

_HISTORY_FOR_CONTEXT = 6
_RESULTS = 10
_SHOPPING_WORDS = re.compile(rf"\b(?:{SHOPPING_WORDS})\b")
# How far "cheaper", "lighter" etc. move from the middle of what was shown
_REFINE_STEP = 0.2
_REFINE_LABELS = {"cheaper": "more affordable", "pricier": "more premium", "lighter": "lighter", "heavier": "bolder"}
_CATEGORIES_LINE = "rings, earrings, necklaces, pendants, bangles and bracelets"

NOT_FOUND_REPLY = (
    "I couldn't find anything in the collection for that. Tell me what kind of piece you have in mind "
    "(a ring, earrings, a necklace, a pendant, a bangle or a bracelet), or a budget or occasion, "
    "and I'll pull up some options."
)
NO_MORE_REPLY = "That's everything I have that matches. Try a wider budget or another style and I'll look again."
PIECE_GONE_REPLY = "I couldn't find that piece any more. Could you pick one from the latest results?"


def _event_products(products: list[Any]) -> list[dict[str, Any]]:
    return [product.model_dump(mode="json") for product in products]


def _recommendations(products: list[Any], *, filters: dict | None = None, query: str | None = None,
                     mode: str = "new", groups: list[Any] | None = None) -> dict[str, Any]:
    """Cards for the page; ``mode`` is "new", "more", "similar", or "matching_set"."""
    event: dict[str, Any] = {
        "type": "recommendations",
        "products": _event_products(products),
        "filters": filters or {},
        "query": query,
        "mode": mode,
    }
    if groups is not None:
        event["groups"] = [
            {"category": g.category, "products": _event_products(g.products)} for g in groups
        ]
    return event


def _token(text: str) -> dict[str, Any]:
    return {"type": "token", "content": text}


async def _streamed(stream: AsyncIterator[str], fallback: str) -> AsyncIterator[dict[str, Any]]:
    """Model tokens, or ``fallback`` if the model fails before saying anything."""
    sent = False
    try:
        async for content in stream:
            sent = True
            yield _token(content)
    except Exception:
        logger.exception("Reply generation failed")
        if not sent:
            yield _token(fallback)


def unavailable_reply(names: list[str]) -> str:
    metals = [name for name in names if name in UNAVAILABLE_METALS]
    items = [name for name in names if name not in UNAVAILABLE_METALS]
    sentences = []
    if metals:
        listed = " or ".join(m for m in metals if m != "other metals") or "other metals"
        sentence = f"The collection is all real gold, so there's no {listed} here"
        if {"silver", "platinum"} & set(metals):
            sentence += ", but white gold has a very similar look"
        sentences.append(sentence + ".")
    if items:
        listed = " or ".join(items)
        sentences.append(f"We don't carry {listed}; the collection has {_CATEGORIES_LINE}.")
    return " ".join(sentences)


def _facts(product: Product, fields: list[str]) -> str:
    """Answers to spec questions, straight from the catalog record."""
    name = (product.name or "This piece").strip()
    gold = " and ".join(product.metal_colours)
    metal = " ".join(filter(None, [product.metal_purity, gold, (product.metal or "gold").lower()]))
    stones = product.stone_types or [g.lower() for g in product.gemstones]
    answers = {
        "price": f"it's priced at {format_inr(product.price)}" if product.price is not None else "I don't have its price",
        "weight": f"it weighs {product.weight_grams} g" if product.weight_grams is not None else "its weight isn't listed",
        "purity": f"it's made in {metal}" if product.metal_purity else "its purity isn't listed",
        "stones": f"it's set with {', '.join(stones)}" if stones else "no stones are listed for it",
        "metal_colour": f"it comes in {gold} gold" if gold else "its gold colour isn't listed",
        "size": f"its size is {product.size}" if product.size else "its size isn't listed; the store team can confirm it",
        "gender": f"it's listed for {product.target_gender.lower()}" if product.target_gender else "it isn't listed for anyone in particular",
    }
    chosen = [answers[field] for field in fields if field in answers] or [
        answers[field] for field in ("price", "purity", "stones", "weight")
    ]
    text = "; ".join(chosen)
    return f"**{name}**: {text[0].upper()}{text[1:]}."


def _middle(values: list[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    return statistics.median(present) if present else None


class ChatService:
    async def respond(
        self,
        message: str,
        history: list[str] | None = None,
        context: ChatContext | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        history = [text for text in (history or []) if text.strip()][-_HISTORY_FOR_CONTEXT:]
        decision = route(message, context)
        handler = getattr(self, f"_{decision.kind}")
        async for event in handler(message, decision, history, context):
            yield event
        yield {"type": "done"}

    # ---------- Answers without a search ----------

    async def _canned(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        yield _token(decision.reply or "")

    async def _unavailable(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        yield _token(f"{unavailable_reply(decision.intent.unavailable)} What would you like to see?")

    async def _overview(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        yield {"type": "status", "message": "Finding matching products"}
        overview = await search_service.catalog_overview()
        samples = [product for group in overview for product in group["samples"]]
        yield _recommendations(samples)
        yield _token(overview_reply(overview))

    async def _ask(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        """A general question, unless it names a product."""
        if await search_service.find_named_products(message):
            async for event in self._search(message, decision, history, context):
                yield event
            return
        yield {"type": "status", "message": "Writing response"}
        fallback = "I'm not sure about that one. I can help you find a piece, or answer questions about gold, diamonds, care and sizing."
        async for event in _streamed(stream_general_answer(message, history), fallback):
            yield event

    # ---------- Searches ----------

    async def _intent(self, message: str, decision: Route, history: list[str], context: ChatContext | None) -> QueryIntent:
        """This message's filters on top of the conversation's."""
        intent = decision.intent
        if settings.llm_intent_extraction:
            try:
                intent = await extract_query_intent(message)
            except Exception:
                logger.exception("Intent extraction failed; using the rules")
        previous = QueryIntent.from_filters(context.filters) if context is not None else conversation_intent(history)
        intent = intent.merged_with(previous)
        if {"silver", "platinum"} & set(intent.unavailable) and not intent.metal_colours:
            intent = intent.model_copy(update={"metal_colours": ["white"]})
        return intent

    async def _search(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        yield {"type": "status", "message": "Finding matching products"}
        intent = await self._intent(message, decision, history, context)
        embedding, named = await asyncio.gather(
            search_service.embed_query(message), search_service.find_named_products(message)
        )
        filtered = intent.has_filters() or bool(intent.sort)
        if not named and not filtered and not _SHOPPING_WORDS.search(normalize(message)):
            distance = await search_service.best_distance(embedding)
            if distance is not None and distance > settings.chat_relevance_max_distance:
                yield _token(NOT_FOUND_REPLY)
                return

        result = await search_service.search(
            message, limit=_RESULTS, intent=intent if filtered else None, embedding=embedding, named_products=named
        )
        filters = {} if named else intent.as_filters()
        yield _recommendations(result.products, filters=filters, query=message)

        notes = []
        if result.relaxed:
            notes.append(
                f"No piece matched every request exactly ({', '.join(result.relaxed)} relaxed); "
                "say these are the closest matches."
            )
        if intent.unavailable:
            yield _token(f"{unavailable_reply(intent.unavailable)}\n\n")
        yield {"type": "status", "message": "Writing response"}
        fallback = (
            f"Here are {len(result.products)} pieces that match." if result.products
            else "I couldn't find pieces matching all of that. Try a different budget, gold colour or type of piece."
        )
        async for event in _streamed(
            stream_recommendation_reply(message, result.products, named_count=len(named), history=history, notes=notes),
            fallback,
        ):
            yield event
        if decision.note:
            yield _token(f"\n\n{decision.note}")

    async def _more(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        context = context or ChatContext()
        intent = QueryIntent.from_filters(context.filters)
        query = context.query or (history[-1] if history else message)
        yield {"type": "status", "message": "Finding more pieces"}
        result = await search_service.search(
            query,
            limit=_RESULTS,
            intent=intent if intent.has_filters() or intent.sort else None,
            exclude_ids=context.shown_ids,
        )
        if not result.products:
            yield _token(NO_MORE_REPLY)
            return
        yield _recommendations(result.products, filters=context.filters, query=query, mode="more")
        count = len(result.products)
        yield _token(f"Here {'is 1 more piece' if count == 1 else f'are {count} more pieces'} in the same vein.")

    async def _refine(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        """Cheaper, pricier, lighter or heavier than the pieces shown."""
        context = context or ChatContext()
        yield {"type": "status", "message": "Finding matching products"}
        intent = decision.intent.merged_with(QueryIntent.from_filters(context.filters))
        shown = await search_service.get_products(context.shown_ids)
        price = _middle([product.price for product in shown])
        weight = _middle([product.weight_grams for product in shown])
        update: dict[str, Any] = {}
        if decision.refine == "cheaper" and price:
            update = {"min_price": None, "max_price": round(price * (1 - _REFINE_STEP))}
        elif decision.refine == "pricier" and price:
            update = {"min_price": round(price * (1 + _REFINE_STEP)), "max_price": None}
        elif decision.refine == "lighter" and weight:
            update = {"min_weight": None, "max_weight": round(weight * (1 - _REFINE_STEP), 2)}
        elif decision.refine == "heavier" and weight:
            update = {"min_weight": round(weight * (1 + _REFINE_STEP), 2), "max_weight": None}
        intent = intent.model_copy(update=update)
        query = context.query or message
        result = await search_service.search(query, limit=_RESULTS, intent=intent if intent.has_filters() else None)
        yield _recommendations(result.products, filters=intent.as_filters(), query=query)
        label = _REFINE_LABELS.get(decision.refine or "", "different")
        notes = [f"The customer asked for {label} pieces than the ones shown before; these are."]
        yield {"type": "status", "message": "Writing response"}
        fallback = (
            f"Here are {len(result.products)} {label} pieces." if result.products
            else f"I couldn't find {label} pieces with the same filters. Try relaxing the budget or the type of piece."
        )
        async for event in _streamed(
            stream_recommendation_reply(f"{query} ({message})", result.products, history=history, notes=notes),
            fallback,
        ):
            yield event

    # ---------- Questions about pieces shown ----------

    async def _detail(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        products = await search_service.get_products(decision.product_ids[:1])
        if not products:
            yield _token(PIECE_GONE_REPLY)
            return
        product = products[0]
        yield {"type": "focus", "product_id": product.product_id}
        if decision.fields:
            yield _token(_facts(product, decision.fields))
            return
        yield {"type": "status", "message": "Writing response"}
        async for event in _streamed(stream_product_answer(message, [product]), _facts(product, [])):
            yield event

    async def _compare(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        products = await search_service.get_products(decision.product_ids)
        if len(products) < 2:
            yield _token("I need two pieces to compare. Try \"compare the first and the third\".")
            return
        yield {"type": "status", "message": "Comparing"}
        fallback = "\n\n".join(_facts(product, []) for product in products)
        async for event in _streamed(stream_product_answer(message, products), fallback):
            yield event

    async def _similar(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        """Pieces that look like a shown one, by image."""
        product_id = decision.product_ids[0]
        yield {"type": "status", "message": "Finding pieces with the same look"}
        found = await image_search_service.similar(product_id, limit=_RESULTS)
        if found is None:
            yield _token(PIECE_GONE_REPLY)
            return
        yield {"type": "focus", "product_id": product_id}
        if not found.products:
            yield _token("I couldn't find other pieces that look like that one.")
            return
        yield _recommendations(found.products, mode="similar")
        names = await search_service.get_products([product_id])
        name = (names[0].name or "that piece").strip() if names else "that piece"
        yield _token(f"Here are pieces that look like **{name}**: a similar shape, gold colour and stones.")

    async def _matching_set(self, message: str, decision: Route, history: list[str], context: ChatContext | None):
        """Pieces from complementary categories that complete the look of a shown product."""
        product_id = decision.product_ids[0]
        yield {"type": "status", "message": "Finding pieces to complete the set"}
        names = await search_service.get_products([product_id])
        product = names[0] if names else None
        if product is None:
            yield _token(PIECE_GONE_REPLY)
            return
        # Pre-select the first two available complement categories
        from app.services.image_search_service import _COMPLEMENTS
        anchor_cat = (product.category or "").strip().lower()
        available = _COMPLEMENTS.get(anchor_cat, [])
        default_cats = available[:2]
        found = await image_search_service.matching_set(product_id, categories=default_cats, limit=6)
        if found is None:
            yield _token(PIECE_GONE_REPLY)
            return
        yield {"type": "focus", "product_id": product_id}
        if not found.groups:
            yield _token("I couldn't find complementary pieces for that one right now.")
            return
        yield _recommendations([], mode="matching_set", groups=found.groups,
                               query=json.dumps({"available_categories": found.available_categories,
                                                 "anchor_category": found.anchor_category,
                                                 "product_id": product_id}))
        name = (product.name or "that piece").strip()
        cats = " and ".join(g.category.lower() for g in found.groups)
        yield _token(f"Here are {cats} that go well with **{name}** — same metal colour and style.")


chat_service = ChatService()
