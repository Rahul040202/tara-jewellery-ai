"""Image similarity search endpoint."""

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.api.endpoints.helper import normalize_category
from app.schemas.product import ImageSearchResponse
from app.services.image_search_service import image_search_service

router = APIRouter(prefix="/search", tags=["search"])

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def is_image_upload(image: UploadFile) -> bool:
    name = (image.filename or "").lower()
    return (image.content_type or "").startswith("image/") or name.endswith((".heic", ".heif"))


@router.post("/image", response_model=ImageSearchResponse, summary="Search by image", description="Upload a jewellery photo and get visually similar catalog products.")
async def search_by_image(
    image: UploadFile = File(..., description="Photo (JPEG, PNG, WebP, HEIC…), up to 8 MB"),
    limit: int = Form(default=12, ge=1, le=50),
    category: str | None = Form(default=None, description="Restrict results to one category"),
):
    if not is_image_upload(image):
        raise HTTPException(status_code=415, detail="image must be a photo such as JPEG, PNG, WebP or HEIC")
    contents = await image.read(MAX_IMAGE_BYTES + 1)
    if len(contents) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="image must be 8 MB or smaller")
    if category:
        category = normalize_category(category)

    try:
        return await image_search_service.search(contents, limit=limit, category=category)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Could not read the uploaded image") from exc
