"""Product catalog endpoints backed by the jewellery_products collection."""

from fastapi import APIRouter, HTTPException, Query, status
from pymongo.errors import DuplicateKeyError

from app.models.product import Product
from app.schemas.product import ProductCreate
from app.services.product_service import (
    create_product,
    delete_product,
    get_product,
    list_products,
    update_product,
)

router = APIRouter(prefix="/products", tags=["products"])


@router.post("", response_model=Product, status_code=status.HTTP_201_CREATED)
async def create_catalog_product(payload: ProductCreate):
    try:
        return await create_product(payload)
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="Product ID already exists") from exc


@router.get("")
async def products(
    limit: int = Query(default=50, ge=1, le=500),
    skip: int = Query(default=0, ge=0),
    category: str | None = None,
    metal: str | None = None,
    purity: str | None = Query(default=None, description="Metal purity, for example 18K"),
    occasion: str | None = None,
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    sort_by: str = Query(
        default="name", pattern="^(name|price|category|weight_grams)$"
    ),
    sort_order: int = Query(default=1, ge=-1, le=1),
):
    if sort_order == 0:
        raise HTTPException(status_code=422, detail="sort_order must be 1 or -1")
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status_code=422, detail="min_price cannot exceed max_price"
        )
    return await list_products(
        limit=limit,
        skip=skip,
        category=category,
        metal=metal,
        metal_purity=purity,
        occasion=occasion,
        min_price=min_price,
        max_price=max_price,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get("/{product_id}")
async def product(product_id: str):
    result = await get_product(product_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return result


@router.put("/{product_id}", response_model=Product)
async def replace_product(product_id: str, payload: ProductCreate):
    if payload.product_id != product_id:
        raise HTTPException(status_code=422, detail="product_id must match the URL")
    result = await update_product(product_id, payload.model_dump(exclude={"product_id"}))
    if result is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return result


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_product(product_id: str):
    if not await delete_product(product_id):
        raise HTTPException(status_code=404, detail="Product not found")
