
"""Jewellery product model."""

from pydantic import BaseModel, ConfigDict, Field


class Product(BaseModel):
    model_config = ConfigDict(extra="allow")

    product_id: str = Field(min_length=1)
    name: str | None = None
    category: str | None = None
    target_gender: str | None = None
    metal: str | None = None
    metal_purity: str | None = None
    gemstones: list[str] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)
    occasion: list[str] = Field(default_factory=list)
    price: float | None = Field(default=None, ge=0)
    size: str | None = None
    weight_grams: float | None = Field(default=None, ge=0)
    image_url: str | None = None
    description: str | None = None
    # Filled by app/scripts/enrich_products.py
    metal_colours: list[str] = Field(default_factory=list)
    stone_types: list[str] = Field(default_factory=list)
    stone_colours: list[str] = Field(default_factory=list)
    look: str | None = None
    # Which extractor set each attribute: "text" or "image"
    attribute_sources: dict[str, str] = Field(default_factory=dict)

    @classmethod
    def from_document(cls, document: dict) -> "Product":
        values = dict(document)
        values.pop("_id", None)
        return cls.model_validate(values)
