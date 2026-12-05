"""Recommendation service built on product search."""

import logging

from app.agents.intent_extraction_agent import extract_query_intent
from app.models.product import Product
from app.schemas.query_intent import QueryIntent
from app.services.search_service import SearchService

logger = logging.getLogger(__name__)


async def recommend_products(
    search: SearchService,
    query: str,
    limit: int = 10,
    *,
    intent: QueryIntent | None = None,
    extract_intent: bool = True,
) -> list[Product]:
    if extract_intent:
        try:
            intent = await extract_query_intent(query)
        except Exception:
            # Recommendations can still use semantic search if intent extraction fails.
            logger.exception("Intent extraction failed; falling back to semantic search")
    return (await search.search(query, limit=limit, intent=intent)).products
