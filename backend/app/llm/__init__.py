"""Shared LLM client and prompt utilities."""

from app.llm.ollama_client import chat, load_model, stream_chat

__all__ = ["chat", "load_model", "stream_chat"]
