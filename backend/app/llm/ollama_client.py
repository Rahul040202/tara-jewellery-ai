"""Ollama client and model lifecycle helpers shared by application agents."""

from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Any

from ollama import AsyncClient

from app.core.config import settings

_client = AsyncClient(
    host=settings.ollama_base_url,
    timeout=settings.ollama_timeout_seconds,
)


async def load_model() -> None:
    """Load the configured model and keep it resident for the app's lifetime."""
    await _client.chat(
        model=settings.ollama_model,
        messages=[
            {"role": "system", "content": "Reply with READY. /no_think"},
            {"role": "user", "content": "READY"},
        ],
        think=False,
        options={"num_predict": 1},
        keep_alive=-1,
    )


async def chat(
    messages: Sequence[Mapping[str, str]],
    *,
    options: Mapping[str, Any] | None = None,
    format: Mapping[str, Any] | str | None = None,
) -> str:
    """Run a non-streaming chat completion with the configured Ollama model."""
    response = await _client.chat(
        model=settings.ollama_model,
        messages=list(messages),
        think=False,
        options=dict(options or {}),
        format=format,
    )
    return response.message.content.strip()


async def stream_chat(
    messages: Sequence[Mapping[str, str]],
    *,
    options: Mapping[str, Any] | None = None,
) -> AsyncIterator[str]:
    """Yield visible assistant text from Ollama, excluding thinking output."""
    response_stream = await _client.chat(
        model=settings.ollama_model,
        messages=list(messages),
        think=False,
        stream=True,
        options=dict(options or {}),
    )
    async for response in response_stream:
        content = response.message.content
        if content:
            yield content
