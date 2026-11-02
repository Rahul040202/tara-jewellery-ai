"""Recommendation agent orchestration."""

from app.services.recommendation_service import recommend_products


async def recommend(query: str, limit: int = 10):
    return await recommend_products(query, limit=limit)
