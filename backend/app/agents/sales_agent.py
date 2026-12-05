"""Sales assistant orchestration for product discovery with Ollama."""

import re
from collections.abc import AsyncIterator, Mapping
from typing import Any

from app.agents.intent_extraction_agent import extract_query_intent
from app.core.config import settings
from app.llm import chat, stream_chat
from app.llm.prompts import load_prompt
from app.services.catalog_overview import format_inr
from app.services.search_service import search_products

_SYSTEM_PROMPT = load_prompt("sales_agent")
_PRODUCT_QA_PROMPT = load_prompt("product_qa")
_JEWELLERY_QA_PROMPT = load_prompt("jewellery_qa")
# Fewer products in the prompt means a faster first token.
_MAX_PROMPT_PRODUCTS = 3
_MAX_DESCRIPTION_CHARS = 240
_REPLY_OPTIONS = {"temperature": 0.4, "num_predict": settings.chat_reply_max_tokens}


def _as_dict(product: Any) -> Mapping[str, Any]:
    if hasattr(product, "model_dump"):
        return product.model_dump(mode="json")
    return product


def _describe(product: Mapping[str, Any], *, detailed: bool) -> str:
    """One compact line per product; only detailed ones include description and size."""
    parts = [str(product.get("name") or "Unnamed product").strip()]
    if product.get("category"):
        parts.append(f"category: {product['category']}")
    metal = " ".join(
        str(product[field]) for field in ("metal_purity", "metal") if product.get(field)
    )
    if metal:
        parts.append(f"metal: {metal}")
    if product.get("metal_colors"):
        parts.append(f"gold colour: {', '.join(product['metal_colors'])}")
    stones = product.get("stone_types") or product.get("gemstones")
    if stones:
        parts.append(f"stones: {', '.join(map(str, stones))}")
    for field in ("stone_colors", "look", "styles", "occasion") if detailed else ("look",):
        value = product.get(field)
        if value:
            parts.append(f"{field.replace('_', ' ')}: {', '.join(map(str, value)) if isinstance(value, list) else value}")
    if product.get("target_gender"):
        parts.append(f"for: {product['target_gender']}")
    if product.get("price") is not None:
        parts.append(f"price: {format_inr(float(product['price']))}")
    if not detailed:
        return " | ".join(parts)
    if product.get("weight_grams") is not None:
        parts.append(f"weight: {product['weight_grams']} g")
    if product.get("size"):
        parts.append(f"size: {product['size']}")
    description = re.sub(r"\s*See more\s*See less\s*$", "", product.get("description") or "")
    description = re.sub(r"\s+", " ", description).strip()
    if description:
        if len(description) > _MAX_DESCRIPTION_CHARS:
            description = description[:_MAX_DESCRIPTION_CHARS].rsplit(" ", 1)[0] + "…"
        parts.append(f"description: {description}")
    return " | ".join(parts)


def _messages(
    message: str,
    products: list[Any],
    named_count: int = 0,
    history: list[str] | None = None,
    notes: list[str] | None = None,
) -> list[dict[str, str]]:
    items = [_as_dict(product) for product in products[:_MAX_PROMPT_PRODUCTS]]
    if not items:
        catalog = "No matching catalog products were found."
    else:
        detailed_count = max(named_count, 1)
        # The page badges the first card "Best match", so the reply must lead with the same piece
        best = "" if named_count else "[Best match] "
        lines = [
            f"{index}. {best if index == 1 else ''}{_describe(item, detailed=index <= detailed_count)}"
            for index, item in enumerate(items, 1)
        ]
        heading = (
            f"The customer asked about product(s) 1-{named_count} by name; "
            "the rest are similar pieces."
            if named_count
            else "Matching catalog products. Product 1 is the best match: the customer sees it first, "
            "marked \"Best match\". Recommend product 1 first, by name; mention the others only as alternatives."
        )
        catalog = f"{heading}\n" + "\n".join(lines)
    earlier = ""
    if history:
        recent = "\n".join(f"- {text}" for text in history[-3:])
        earlier = f"Earlier customer messages (oldest first):\n{recent}\n\n"
    if notes:
        catalog += "\n\nNotes for your reply:\n" + "\n".join(f"- {note}" for note in notes)
    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": f"{earlier}Customer request: {message}\n\n{catalog}"},
    ]


async def recommend(message: str) -> dict[str, Any]:
    """Find catalog products and ask Qwen to write a grounded sales response."""
    intent = await extract_query_intent(message)
    products = await search_products(message, intent=intent)
    assistant_message = await chat(_messages(message, products), options=_REPLY_OPTIONS)
    return {
        "message": assistant_message,
        "products": products,
    }


async def stream_recommendation_reply(
    message: str,
    products: list[Any],
    *,
    named_count: int = 0,
    history: list[str] | None = None,
    notes: list[str] | None = None,
) -> AsyncIterator[str]:
    """Stream the grounded assistant reply for already retrieved products."""
    async for content in stream_chat(
        _messages(message, products, named_count, history, notes),
        options=_REPLY_OPTIONS,
    ):
        yield content


async def stream_product_answer(message: str, products: list[Any]) -> AsyncIterator[str]:
    """Answer a question about specific pieces (one, or two to compare) from their details."""
    lines = "\n".join(f"{index}. {_describe(_as_dict(p), detailed=True)}" for index, p in enumerate(products, 1))
    messages = [
        {"role": "system", "content": _PRODUCT_QA_PROMPT},
        {"role": "user", "content": f"Customer question: {message}\n\nThe piece(s) they mean:\n{lines}"},
    ]
    async for content in stream_chat(messages, options=_REPLY_OPTIONS):
        yield content


async def stream_general_answer(message: str, history: list[str] | None = None) -> AsyncIterator[str]:
    """Answer a general jewellery question, with no catalog products."""
    earlier = ""
    if history:
        earlier = "Earlier customer messages (oldest first):\n" + "\n".join(f"- {t}" for t in history[-3:]) + "\n\n"
    messages = [
        {"role": "system", "content": _JEWELLERY_QA_PROMPT},
        {"role": "user", "content": f"{earlier}Customer question: {message}"},
    ]
    async for content in stream_chat(messages, options=_REPLY_OPTIONS):
        yield content
