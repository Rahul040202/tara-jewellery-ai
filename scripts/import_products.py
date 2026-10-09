"""Import product records into configured database services."""

from app.services.ingestion_service import ingest_products


if __name__ == "__main__":
    import asyncio

    print(asyncio.run(ingest_products()))
