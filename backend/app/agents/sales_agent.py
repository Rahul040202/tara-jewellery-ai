"""Sales assistant orchestration for product discovery with Ollama."""

import json
from collections.abc import AsyncIterator
from typing import Any

from app.agents.intent_extraction_agent import extract_query_intent
from app.llm import chat, stream_chat
from app.llm.prompts import load_prompt
from app.services.search_service import search_products

_SYSTEM_PROMPT = load_prompt("sales_agent")


def _messages(message: str, products: list[Any]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Customer request: {message}\n\n"
                "Matching catalog products (JSON):\n"
                f"{json.dumps(products, ensure_ascii=False, default=str)}"
            ),
        },
    ]


async def recommend(message: str) -> dict[str, Any]:
    """Find catalog products and ask Qwen to write a grounded sales response."""
    intent = await extract_query_intent(message)
    products = await search_products(message, intent=intent)
    assistant_message = await chat(
        _messages(message, products),
        options={"temperature": 0.4},
    )
    return {
        "message": assistant_message,
        "products": products,
    }


async def stream_recommendation_reply(
    message: str,
    products: list[Any],
) -> AsyncIterator[str]:
    """Stream the grounded assistant reply for already retrieved products."""
    async for content in stream_chat(
        _messages(message, products),
        options={"temperature": 0.4},
    ):
        yield content
