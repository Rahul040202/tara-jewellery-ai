"""Skip the Ollama integration tests when no Ollama server is reachable."""

import httpx
import pytest

from app.core.config import settings


def _ollama_reachable() -> bool:
    try:
        return httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=2).is_success
    except httpx.HTTPError:
        return False


def pytest_collection_modifyitems(config, items):
    if _ollama_reachable():
        return
    skip = pytest.mark.skip(reason=f"Ollama is not reachable at {settings.ollama_base_url}")
    for item in items:
        item.add_marker(skip)
