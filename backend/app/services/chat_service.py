"""Answer a chat message: route it, search if needed, and stream the reply as events."""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.agents.intent_extraction_agent import extract_query_intent
from app.agents.sales_agent import (
    stream_general_answer,
    stream_product_answer,
    stream_recommendation_reply,
)
from app.constants.chat_patterns import SHOPPING_WORDS
from app.core.config import settings
from app.domain import refine
from app.domain.catalog_overview import overview_reply
from app.domain.chat_context import ChatContext
from app.domain.chat_replies import (
    COMPARE_NEEDS_TWO,
    GENERAL_FALLBACK,
    NO_MORE_REPLY,
    NOT_FOUND_REPLY,
    PIECE_GONE_REPLY,
    product_facts,
    unavailable_reply,
)
from app.domain.intent_rules import conversation_intent
from app.domain.query_intent import QueryIntent
from app.domain.routing import Route, route
from app.domain.small_talk import normalize
from app.services.chat_events import Event, done, focus, recommendations, status, streamed, token
from app.services.image_search_service import _COMPLEMENTS, ImageSearchService
from app.services.search_service import SearchService

logger = logging.getLogger(__name__)

_HISTORY_FOR_CONTEXT = 6
_RESULTS = 10
_SHOPPING_WORDS = re.compile(rf"\b(?:{SHOPPING_WORDS})\b")


@dataclass
class Turn:
    """One customer message and what the page knows about the conversation."""

    message: str
    route: Route
    history: list[str]
    context: ChatContext | None


class ChatService:
    def __init__(self, search: SearchService, image_search: ImageSearchService) -> None:
        self.search = search
        self.image_search = image_search

    async def respond(
        self,
        message: str,
        history: list[str] | None = None,
        context: ChatContext | None = None,
    ) -> AsyncIterator[Event]:
        history = [text for text in (history or []) if text.strip()][-_HISTORY_FOR_CONTEXT:]
        turn = Turn(message, route(message, context), history, context)
        handler = getattr(self, f"_{turn.route.kind}")
        async for event in handler(turn):
            yield event
        yield done()

    # ---------- Answers without a search ----------

    async def _canned(self, turn: Turn):
        yield token(turn.route.reply or "")

    async def _unavailable(self, turn: Turn):
        yield token(f"{unavailable_reply(turn.route.intent.unavailable)} What would you like to see?")

    async def _overview(self, turn: Turn):
        yield status("Finding matching products")
        overview = await self.search.catalog_overview()
        samples = [product for group in overview for product in group["samples"]]
        yield recommendations(samples)
        yield token(overview_reply(overview))

    async def _ask(self, turn: Turn):
        """A general question, unless it names a product."""
        if await self.search.find_named_products(turn.message):
            async for event in self._search(turn):
                yield event
            return
        yield status("Writing response")
        async for event in streamed(stream_general_answer(turn.message, turn.history), GENERAL_FALLBACK):
            yield event

    # ---------- Searches ----------

    async def _intent(self, turn: Turn) -> QueryIntent:
        """This message's filters on top of the conversation's."""
        intent = turn.route.intent
        if settings.llm_intent_extraction:
            try:
                intent = await extract_query_intent(turn.message)
            except Exception:
                logger.exception("Intent extraction failed; using the rules")
        if turn.context is not None:
            previous = QueryIntent.from_filters(turn.context.filters)
        else:
            previous = conversation_intent(turn.history)
        intent = intent.merged_with(previous)
        if {"silver", "platinum"} & set(intent.unavailable) and not intent.metal_colours:
            intent = intent.model_copy(update={"metal_colours": ["white"]})
        return intent

    async def _search(self, turn: Turn):
        message = turn.message
        yield status("Finding matching products")
        intent = await self._intent(turn)
        embedding, named = await asyncio.gather(
            self.search.embed_query(message), self.search.find_named_products(message)
        )
        filtered = intent.has_filters() or bool(intent.sort)
        if not named and not filtered and not _SHOPPING_WORDS.search(normalize(message)):
            distance = await self.search.best_distance(embedding)
            if distance is not None and distance > settings.chat_relevance_max_distance:
                yield token(NOT_FOUND_REPLY)
                return

        result = await self.search.search(
            message, limit=_RESULTS, intent=intent if filtered else None, embedding=embedding, named_products=named
        )
        filters = {} if named else intent.as_filters()
        yield recommendations(result.products, filters=filters, query=message)

        notes = []
        if result.relaxed:
            notes.append(
                f"No piece matched every request exactly ({', '.join(result.relaxed)} relaxed); "
                "say these are the closest matches."
            )
        if intent.unavailable:
            yield token(f"{unavailable_reply(intent.unavailable)}\n\n")
        yield status("Writing response")
        fallback = (
            f"Here are {len(result.products)} pieces that match." if result.products
            else "I couldn't find pieces matching all of that. Try a different budget, gold colour or type of piece."
        )
        reply = stream_recommendation_reply(
            message, result.products, named_count=len(named), history=turn.history, notes=notes
        )
        async for event in streamed(reply, fallback):
            yield event
        if turn.route.note:
            yield token(f"\n\n{turn.route.note}")

    async def _more(self, turn: Turn):
        context = turn.context or ChatContext()
        intent = QueryIntent.from_filters(context.filters)
        query = context.query or (turn.history[-1] if turn.history else turn.message)
        yield status("Finding more pieces")
        result = await self.search.search(
            query,
            limit=_RESULTS,
            intent=intent if intent.has_filters() or intent.sort else None,
            exclude_ids=context.shown_ids,
        )
        if not result.products:
            yield token(NO_MORE_REPLY)
            return
        yield recommendations(result.products, filters=context.filters, query=query, mode="more")
        count = len(result.products)
        yield token(f"Here {'is 1 more piece' if count == 1 else f'are {count} more pieces'} in the same vein.")

    async def _refine(self, turn: Turn):
        """Cheaper, pricier, lighter or heavier than the pieces shown."""
        context = turn.context or ChatContext()
        yield status("Finding matching products")
        shown = await self.search.get_products(context.shown_ids)
        intent = turn.route.intent.merged_with(QueryIntent.from_filters(context.filters))
        intent = refine.refined(intent, turn.route.refine, shown)
        query = context.query or turn.message
        result = await self.search.search(query, limit=_RESULTS, intent=intent if intent.has_filters() else None)
        yield recommendations(result.products, filters=intent.as_filters(), query=query)
        label = refine.LABELS.get(turn.route.refine or "", "different")
        notes = [f"The customer asked for {label} pieces than the ones shown before; these are."]
        yield status("Writing response")
        fallback = (
            f"Here are {len(result.products)} {label} pieces." if result.products
            else f"I couldn't find {label} pieces with the same filters. Try relaxing the budget or the type of piece."
        )
        reply = stream_recommendation_reply(f"{query} ({turn.message})", result.products, history=turn.history, notes=notes)
        async for event in streamed(reply, fallback):
            yield event

    # ---------- Questions about pieces shown ----------

    async def _detail(self, turn: Turn):
        products = await self.search.get_products(turn.route.product_ids[:1])
        if not products:
            yield token(PIECE_GONE_REPLY)
            return
        product = products[0]
        yield focus(product.product_id)
        if turn.route.fields:
            yield token(product_facts(product, turn.route.fields))
            return
        yield status("Writing response")
        async for event in streamed(stream_product_answer(turn.message, [product]), product_facts(product, [])):
            yield event

    async def _compare(self, turn: Turn):
        products = await self.search.get_products(turn.route.product_ids)
        if len(products) < 2:
            yield token(COMPARE_NEEDS_TWO)
            return
        yield status("Comparing")
        fallback = "\n\n".join(product_facts(product, []) for product in products)
        async for event in streamed(stream_product_answer(turn.message, products), fallback):
            yield event

    async def _similar(self, turn: Turn):
        """Pieces that look like a shown one, by image."""
        product_id = turn.route.product_ids[0]
        yield status("Finding pieces with the same look")
        found = await self.image_search.similar(product_id, limit=_RESULTS)
        if found is None:
            yield token(PIECE_GONE_REPLY)
            return
        yield focus(product_id)
        if not found.products:
            yield token("I couldn't find other pieces that look like that one.")
            return
        yield recommendations(found.products, mode="similar")
        names = await self.search.get_products([product_id])
        name = (names[0].name or "that piece").strip() if names else "that piece"
        yield token(f"Here are pieces that look like **{name}**: a similar shape, gold colour and stones.")

    async def _matching_set(self, turn: Turn):
        """Pieces from complementary categories that complete the look of a shown product."""
        product_id = turn.route.product_ids[0]
        yield status("Finding pieces to complete the set")
        names = await self.search.get_products([product_id])
        product = names[0] if names else None
        if product is None:
            yield token(PIECE_GONE_REPLY)
            return
        # Pre-select the first two available complement categories
        available = _COMPLEMENTS.get((product.category or "").strip().lower(), [])
        found = await self.image_search.matching_set(product_id, categories=available[:2], limit=6)
        if found is None:
            yield token(PIECE_GONE_REPLY)
            return
        yield focus(product_id)
        if not found.groups:
            yield token("I couldn't find complementary pieces for that one right now.")
            return
        query = json.dumps({
            "available_categories": found.available_categories,
            "anchor_category": found.anchor_category,
            "product_id": product_id,
        })
        yield recommendations([], mode="matching_set", groups=found.groups, query=query)
        name = (product.name or "that piece").strip()
        cats = " and ".join(g.category.lower() for g in found.groups)
        yield token(f"Here are {cats} that go well with **{name}** — same metal colour and style.")
