"""Recommendation service built on product search."""

import logging

from app.agents.intent_extraction_agent import extract_query_intent
from app.models.product import Product
from app.services.search_service import search_products

logger = logging.getLogger(__name__)

async def recommend_products(query: str, limit: int = 8) -> list[Product]:
    try:
        intent = await extract_query_intent(query)
    except Exception:
        # Recommendations can still use semantic search if LLM extraction fails.
        logger.exception("Intent extraction failed; falling back to semantic search")
        intent = None
    return await search_products(query, limit=limit, intent=intent)
