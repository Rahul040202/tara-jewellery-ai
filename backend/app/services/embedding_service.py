"""Text embedding adapter used by product search."""

from collections.abc import Sequence


async def embed_text(text: str) -> Sequence[float]:
    """Return an embedding for text.

    This placeholder keeps the embedding boundary isolated until a model and
    runtime are configured. Production search can replace this implementation.
    """
    raise RuntimeError("No embedding model is configured")
