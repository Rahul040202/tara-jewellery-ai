"""Administrative maintenance endpoints."""

from fastapi import APIRouter, Request

from app.services.ingestion_service import ingest_products

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/ingest")
async def ingest(request: Request):
    return await ingest_products(
        request.app.state.mongo_products,
        request.app.state.chroma_product_texts,
    )
