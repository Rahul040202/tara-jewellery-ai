"""Vector database access layer."""

from collections.abc import Sequence


async def search_by_embedding(
    embedding: Sequence[float], limit: int = 8
) -> list[str]:
    """Return matching catalog IDs from ChromaDB.

    ChromaDB collection configuration is intentionally deferred until its
    connection details and collection schema are configured.
    """
    raise RuntimeError("ChromaDB is not configured")
