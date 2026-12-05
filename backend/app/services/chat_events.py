"""Events the chat streams to the page."""

import logging
from collections.abc import AsyncIterator
from typing import Any

logger = logging.getLogger(__name__)

Event = dict[str, Any]


def token(text: str) -> Event:
    return {"type": "token", "content": text}


def status(message: str) -> Event:
    return {"type": "status", "message": message}


def focus(product_id: str) -> Event:
    return {"type": "focus", "product_id": product_id}


def done() -> Event:
    return {"type": "done"}


def _products(products: list[Any]) -> list[dict[str, Any]]:
    return [product.model_dump(mode="json") for product in products]


def recommendations(products: list[Any], *, filters: dict | None = None, query: str | None = None,
                    mode: str = "new", groups: list[Any] | None = None) -> Event:
    """Cards for the page; ``mode`` is "new", "more", "similar", or "matching_set"."""
    event: Event = {
        "type": "recommendations",
        "products": _products(products),
        "filters": filters or {},
        "query": query,
        "mode": mode,
    }
    if groups is not None:
        event["groups"] = [{"category": g.category, "products": _products(g.products)} for g in groups]
    return event


async def streamed(stream: AsyncIterator[str], fallback: str) -> AsyncIterator[Event]:
    """Model tokens, or ``fallback`` if the model fails before saying anything."""
    sent = False
    try:
        async for content in stream:
            sent = True
            yield token(content)
    except Exception:
        logger.exception("Reply generation failed")
        if not sent:
            yield token(fallback)
