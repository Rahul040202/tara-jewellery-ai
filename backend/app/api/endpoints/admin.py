"""Administrative maintenance endpoints."""

from fastapi import APIRouter

from app.services.ingestion_service import ingest_products

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/ingest")
async def ingest():
    return await ingest_products()
