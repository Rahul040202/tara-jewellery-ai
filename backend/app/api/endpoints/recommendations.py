"""Product recommendation endpoint."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.recommendation_service import recommend_products

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


class RecommendationRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=50)


@router.post("")
async def recommendations(request: RecommendationRequest):
    return await recommend_products(request.query, limit=request.limit)
