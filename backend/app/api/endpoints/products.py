"""Product catalog endpoints."""

from fastapi import APIRouter, HTTPException, Query

from app.services.product_service import get_product, list_products

router = APIRouter(prefix="/products", tags=["products"])


@router.get("")
async def products(limit: int = Query(default=50, ge=1, le=200)):
    return await list_products(limit=limit)


@router.get("/{product_id}")
async def product(product_id: str):
    result = await get_product(product_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return result
