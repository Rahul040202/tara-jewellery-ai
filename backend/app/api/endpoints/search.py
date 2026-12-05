"""Search endpoints: by photo, similar pieces, and the next page of a chat search."""

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from app.api.deps import ImageSearch, Search
from app.schemas.product import (
    ImageSearchResponse,
    MatchingSetResponse,
    ProductSearchRequest,
    ProductSearchResponse,
    SimilarProductsResponse,
)
from app.schemas.query_intent import QueryIntent
from app.services.image_search_service import ALL_CATEGORIES
from app.services.product_validation import normalize_category

router = APIRouter(prefix="/search", tags=["search"])

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def is_image_upload(image: UploadFile) -> bool:
    name = (image.filename or "").lower()
    return (image.content_type or "").startswith("image/") or name.endswith((".heic", ".heif"))


@router.post("/image", response_model=ImageSearchResponse, summary="Search by image", description="Upload a jewellery photo and get visually similar catalog products.")
async def search_by_image(
    finder: ImageSearch,
    image: UploadFile = File(..., description="Photo (JPEG, PNG, WebP, HEIC…), up to 8 MB"),
    limit: int = Form(default=12, ge=1, le=50),
    category: str | None = Form(
        default=None,
        description='Restrict results to one category, or "all"; by default the detected category when the match is clear',
    ),
):
    if not is_image_upload(image):
        raise HTTPException(status_code=415, detail="image must be a photo such as JPEG, PNG, WebP or HEIC")
    contents = await image.read(MAX_IMAGE_BYTES + 1)
    if len(contents) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="image must be 8 MB or smaller")
    if category and category.strip().lower() != ALL_CATEGORIES:
        category = normalize_category(category)
    elif category:
        category = ALL_CATEGORIES

    try:
        return await finder.search(contents, limit=limit, category=category)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Could not read the uploaded image") from exc


@router.get(
    "/similar/{product_id}",
    response_model=SimilarProductsResponse,
    summary="Similar pieces",
    description="Catalog pieces that look like this one, in the same category.",
)
async def similar_products(finder: ImageSearch, product_id: str, limit: int = Query(default=12, ge=1, le=50)):
    result = await finder.similar(product_id, limit=limit)
    if result is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return result


@router.get(
    "/matching-set/{product_id}",
    response_model=MatchingSetResponse,
    summary="Complete the set",
    description=(
        "Pieces from complementary categories that match a catalog product's style. "
        "Pass ?categories=Earrings,Bangles to fetch products for those groups; "
        "omit to get just the available_categories chip list."
    ),
)
async def matching_set(
    finder: ImageSearch,
    product_id: str,
    categories: str = Query(default="", description="Comma-separated categories to load, e.g. Earrings,Bangles"),
    limit: int = Query(default=6, ge=1, le=20),
):
    cats = [c.strip() for c in categories.split(",") if c.strip()] if categories else []
    result = await finder.matching_set(product_id, categories=cats, limit=limit)
    if result is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return result


@router.post(
    "/matching-set/from-image",
    response_model=MatchingSetResponse,
    summary="Complete the set from photo",
    description=(
        "Upload a jewellery photo and get complementary pieces from other categories. "
        "Pass ?categories=Earrings,Bangles to fetch products for those groups."
    ),
)
async def matching_set_from_image(
    finder: ImageSearch,
    image: UploadFile = File(..., description="Photo (JPEG, PNG, WebP, HEIC…), up to 8 MB"),
    categories: str = Form(default="", description="Comma-separated categories to load"),
    limit: int = Form(default=6, ge=1, le=20),
):
    if not is_image_upload(image):
        raise HTTPException(status_code=415, detail="image must be a photo such as JPEG, PNG, WebP or HEIC")
    contents = await image.read(MAX_IMAGE_BYTES + 1)
    if len(contents) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="image must be 8 MB or smaller")
    cats = [c.strip() for c in categories.split(",") if c.strip()] if categories else []
    return await finder.matching_set_from_image(contents, categories=cats, limit=limit)


@router.post(
    "/products",
    response_model=ProductSearchResponse,
    summary="More results",
    description="The next pieces for a chat search, skipping the ones already shown.",
)
async def more_products(search: Search, request: ProductSearchRequest):
    intent = QueryIntent.from_filters(request.filters)
    result = await search.search(
        request.query,
        limit=request.limit,
        intent=intent if intent.has_filters() or intent.sort else None,
        exclude_ids=request.exclude_ids,
    )
    return ProductSearchResponse(products=result.products)
