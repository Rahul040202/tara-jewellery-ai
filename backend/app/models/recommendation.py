"""Recommendation domain models."""

from pydantic import BaseModel

from app.models.product import Product


class Recommendation(BaseModel):
    products: list[Product]
    explanation: str | None = None
