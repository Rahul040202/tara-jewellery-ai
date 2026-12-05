"""Product catalog API endpoints."""
from pathlib import PurePosixPath
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from pymongo.errors import DuplicateKeyError

from app.api.deps import Products
from app.core.exceptions import InvalidInputError
from app.db.image_store import image_store
from app.domain.product import Product
from app.domain.product_validation import canonical_category, prepare_product
from app.schemas.product import (
    ProductCreateRequest,
    ProductCreateResponse,
    ProductDeleteRequest,
    ProductDeleteResponse,
    ProductGetByIdRequest,
    ProductGetByIdResponse,
    ProductImportRequest,
    ProductImportResponse,
    ProductListRequest,
    ProductListResponse,
    ProductUpdateRequest,
    ProductUpdateResponse,
)
from app.services.product_import import parse_workbook, save_images

router = APIRouter(prefix="/products", tags=["products"])


@router.post("/add", response_model=ProductCreateResponse, status_code=status.HTTP_201_CREATED, summary="Add product", description="Add one product to the catalog.", response_description="The created product.")
async def add_product(
    catalog: Products,
    product_details: Annotated[ProductCreateRequest, Form()],
    image: UploadFile = File(..., description="Product image file"),
):
    try:
        product_details = prepare_product(product_details)
        if PurePosixPath(image.filename or "").suffix.lower() != ".jpg":
            raise InvalidInputError("image must be a jpg file")
        image_store.save(product_details.category, product_details.product_id, await image.read())
        product = await catalog.create_product(Product.model_validate(product_details.model_dump()))
        return ProductCreateResponse(product_id=product.product_id, created=True)
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="Product ID already exists") from exc


@router.post("/import", response_model=ProductImportResponse, status_code=status.HTTP_201_CREATED, summary="Import products", description="Upload an Excel workbook and ZIP of product images. Workbook headers must match product field names.")
async def import_products(
    catalog: Products,
    excel_file: UploadFile = File(..., description="Excel .xlsx file with a header row"),
    images_zip: UploadFile = File(..., description="ZIP containing images named {product_id}.{extension}"),
):
    import_request = ProductImportRequest(excel_file=excel_file, images_zip=images_zip)
    products = parse_workbook(await import_request.excel_file.read())
    save_images(products, await import_request.images_zip.read(), image_store)
    try:
        saved = await catalog.create_products([Product.model_validate(product.model_dump()) for product in products])
    except DuplicateKeyError as exc:
        raise HTTPException(status_code=409, detail="A product ID already exists") from exc
    return ProductImportResponse(imported=bool(saved), products=saved)


@router.get("", response_model=ProductListResponse, summary="Get products", description="Get products matching catalog filters.")
async def get_products(
    catalog: Products,
    limit: int = Query(default=50, ge=1, le=500, examples=[50]),
    skip: int = Query(default=0, ge=0, examples=[0]),
    category: str | None = Query(default=None, examples=["Rings"]),
    metal: str | None = Query(default=None, examples=["Gold"]),
    purity: str | None = Query(default=None, description="Metal purity", examples=["18K"]),
    target_gender: str | None = Query(default=None),
    gemstones: list[str] | None = Query(default=None),
    styles: list[str] | None = Query(default=None),
    occasion: list[str] | None = Query(default=None, examples=["Engagement"]),
    min_price: float | None = Query(default=None, ge=0, examples=[500]),
    max_price: float | None = Query(default=None, ge=0, examples=[2000]),
    sort_by: str = Query(default="name", pattern="^(name|price|category|weight_grams)$", examples=["price"]),
    sort_order: int = Query(default=1, ge=-1, le=1, examples=[1]),
):
    filters = ProductListRequest(
        limit=limit,
        skip=skip,
        category=canonical_category(category) if category else None,
        metal=metal,
        purity=purity,
        target_gender=target_gender,
        gemstones=gemstones or [],
        styles=styles or [],
        occasion=occasion or [],
        min_price=min_price,
        max_price=max_price,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    if filters.sort_order == 0:
        raise HTTPException(status_code=422, detail="sort_order must be 1 or -1")
    if filters.min_price is not None and filters.max_price is not None and filters.min_price > filters.max_price:
        raise HTTPException(status_code=422, detail="min_price cannot exceed max_price")
    products = await catalog.list_products(
        limit=filters.limit,
        skip=filters.skip,
        category=filters.category,
        metal=filters.metal,
        metal_purity=filters.purity,
        target_gender=filters.target_gender,
        gemstones=filters.gemstones,
        styles=filters.styles,
        occasion=filters.occasion,
        min_price=filters.min_price,
        max_price=filters.max_price,
        sort_by=filters.sort_by,
        sort_order=filters.sort_order,
    )
    return {"products": products}


@router.get("/{product_id}", response_model=ProductGetByIdResponse, summary="Get product", description="Get one product by ID.")
async def get_product_by_id(catalog: Products, product_id: str):
    request = ProductGetByIdRequest(product_id=product_id)
    result = await catalog.get_product(request.product_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return result


@router.put("/{product_id}", response_model=ProductUpdateResponse, summary="Update product", description="Update fields for one product.")
async def update_catalog_product(catalog: Products, product_id: str, payload: ProductUpdateRequest):
    result = await catalog.update_product(product_id, payload.model_dump(exclude_unset=True))
    if result is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return ProductUpdateResponse(product=result)


@router.delete("", response_model=ProductDeleteResponse, summary="Delete products", description="Delete products by a list of IDs.")
async def remove_products(catalog: Products, payload: ProductDeleteRequest):
    deleted, product_ids = await catalog.delete_products(payload.product_ids)
    return ProductDeleteResponse(deleted=deleted, product_ids=product_ids)
