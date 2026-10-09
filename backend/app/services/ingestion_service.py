"""Product ingestion orchestration."""


async def ingest_products() -> dict[str, int | str]:
    """Ingest source catalog records when a source is configured."""
    return {"status": "not_configured", "ingested": 0}
