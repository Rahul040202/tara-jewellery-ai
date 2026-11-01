"""Structured catalog filters extracted from a natural language query."""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

ProductCategory = Literal[
    "Bangles",
    "Bracelets",
    "Earrings",
    "Necklaces",
    "Pendants",
    "Rings",
]
TargetGender = Literal["Kids", "Men", "Unisex", "Women"]
Metal = Literal["Gold"]
MetalPurity = Literal["9K", "14K", "18K", "22K"]
Gemstone = Literal["Diamond", "Stone"]


class QueryIntent(BaseModel):
    """Product attributes and price bounds that can constrain vector search."""

    model_config = ConfigDict(extra="forbid")

    category: ProductCategory | None = Field(
        default=None, description="Catalog product category"
    )
    target_gender: TargetGender | None = Field(
        default=None, description="Intended wearer"
    )
    metal: Metal | None = Field(default=None, description="Metal type or color")
    metal_purity: MetalPurity | None = Field(default=None, description="Metal purity")
    gemstones: list[Gemstone] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)
    occasion: list[str] = Field(default_factory=list)
    min_price: float | None = Field(default=None, ge=0)
    max_price: float | None = Field(default=None, ge=0)

    @field_validator(
        "category", "target_gender", "metal", "metal_purity", mode="before"
    )
    @classmethod
    def normalize_literal_case(cls, value: object, info: ValidationInfo) -> object:
        if not isinstance(value, str):
            return value
        choices = {
            "category": (
                "Bangles",
                "Bracelets",
                "Earrings",
                "Necklaces",
                "Pendants",
                "Rings",
            ),
            "target_gender": ("Kids", "Men", "Unisex", "Women"),
            "metal": ("Gold",),
            "metal_purity": ("9K", "14K", "18K", "22K"),
        }
        return next(
            (
                choice
                for choice in choices[info.field_name]
                if choice.casefold() == value.casefold()
            ),
            value,
        )

    @field_validator("gemstones", mode="before")
    @classmethod
    def normalize_gemstone_case(cls, values: object) -> object:
        if not isinstance(values, list):
            return values
        choices = ("Diamond", "Stone")
        return [
            next(
                (choice for choice in choices if (
                    isinstance(value, str) and choice.casefold() == value.casefold()
                )),
                value,
            )
            for value in values
        ]

    @model_validator(mode="after")
    def validate_price_range(self) -> "QueryIntent":
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price cannot exceed max_price")
        return self

    def to_chroma_where(self) -> dict[str, object] | None:
        """Build a Chroma metadata filter from the extracted product attributes."""
        conditions: list[dict[str, object]] = []
        for field in ("category", "target_gender", "metal", "metal_purity"):
            value = getattr(self, field)
            if value:
                conditions.append({field: {"$eq": value}})

        for field in ("gemstones", "styles", "occasion"):
            for value in getattr(self, field):
                conditions.append({field: {"$contains": value}})

        if self.min_price is not None:
            conditions.append({"price": {"$gte": self.min_price}})
        if self.max_price is not None:
            conditions.append({"price": {"$lte": self.max_price}})

        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}
