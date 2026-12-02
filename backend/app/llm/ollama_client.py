"""Ollama client and model lifecycle helpers shared by application agents."""

import logging
import re
from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Any

from ollama import AsyncClient

from app.core.config import settings

logger = logging.getLogger(__name__)

_client = AsyncClient(
    host=settings.ollama_base_url,
    timeout=settings.ollama_timeout_seconds,
)

_THINK_OPEN = "<think>"
_THINK_CLOSE = "</think>"
_THINK_BLOCK = re.compile(r"^\s*(?:<think>)?.*?</think>\s*", re.DOTALL)

# Cached ``think`` flag for the configured model.
_think_flag: bool | None = None
_think_probed = False


async def _resolve_think_flag() -> bool | None:
    """Pick the ``think`` flag that keeps reasoning out of the reply.

    Thinking-only models ignore ``think=False`` and leak reasoning into the
    content; ``think=True`` routes it to ``message.thinking`` instead.
    """
    global _think_flag, _think_probed
    if _think_probed:
        return _think_flag
    try:
        info = await _client.show(settings.ollama_model)
        capabilities = set(info.capabilities or [])
        template = info.template or ""
        if "thinking" not in capabilities:
            _think_flag = None
        elif template and not re.search(r"\.Think\b", template):
            logger.warning(
                "Model %s always reasons before answering; replies will be slow. "
                "Use a non-thinking (instruct) model for lower latency.",
                settings.ollama_model,
            )
            _think_flag = True
        else:
            _think_flag = False
        _think_probed = True
    except Exception:
        logger.exception("Could not inspect Ollama model; assuming think=False")
        _think_flag = False
    return _think_flag


def strip_thinking(text: str) -> str:
    """Remove a leaked reasoning block."""
    if _THINK_CLOSE not in text:
        return text.strip()
    return _THINK_BLOCK.sub("", text, count=1).strip()


class _ThinkStreamFilter:
    """Drop a leading ``<think>...</think>`` block from a stream."""

    def __init__(self) -> None:
        self._buffer = ""
        self._state = "start"  # start | thinking | passthrough

    def feed(self, text: str) -> str:
        if self._state == "passthrough":
            return text
        self._buffer += text
        if self._state == "start":
            head = self._buffer.lstrip()
            if not head or (len(head) < len(_THINK_OPEN) and _THINK_OPEN.startswith(head)):
                return ""  # Maybe a partial tag; wait.
            if not head.startswith(_THINK_OPEN):
                self._state = "passthrough"
                out, self._buffer = self._buffer, ""
                return out
            self._state = "thinking"
        end = self._buffer.find(_THINK_CLOSE)
        if end == -1:
            return ""
        out = self._buffer[end + len(_THINK_CLOSE):].lstrip()
        self._buffer = ""
        self._state = "passthrough"
        return out

    def flush(self) -> str:
        out = self._buffer if self._state == "start" else ""
        self._buffer = ""
        return out


async def load_model() -> None:
    """Load the configured model and keep it resident for the app's lifetime."""
    think = await _resolve_think_flag()
    await _client.chat(
        model=settings.ollama_model,
        messages=[{"role": "user", "content": "READY"}],
        think=think,
        options={"num_predict": 1},
        keep_alive=settings.ollama_keep_alive,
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
        think=await _resolve_think_flag(),
        options=dict(options or {}),
        format=format,
        keep_alive=settings.ollama_keep_alive,
    )
    return strip_thinking(response.message.content or "")


async def stream_chat(
    messages: Sequence[Mapping[str, str]],
    *,
    options: Mapping[str, Any] | None = None,
) -> AsyncIterator[str]:
    """Yield visible assistant text from Ollama, excluding thinking output."""
    response_stream = await _client.chat(
        model=settings.ollama_model,
        messages=list(messages),
        think=await _resolve_think_flag(),
        stream=True,
        options=dict(options or {}),
        keep_alive=settings.ollama_keep_alive,
    )
    think_filter = _ThinkStreamFilter()
    async for response in response_stream:
        content = think_filter.feed(response.message.content or "")
        if content:
            yield content
    tail = think_filter.flush()
    if tail:
        yield tail
