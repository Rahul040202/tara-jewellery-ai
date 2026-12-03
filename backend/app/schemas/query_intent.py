"""Structured catalog filters extracted from a natural language query."""

import re
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.constants.catalog import (
    CATEGORIES,
    GEMSTONES,
    METAL_PURITIES,
    METALS,
    TARGET_GENDERS,
)
from app.constants.intent_patterns import (
    EVIDENCE_PATTERNS,
    MIN_SOFT_TOKEN_LENGTH,
    PRICE_EVIDENCE,
    SOFT_STEM_LENGTH,
    SOFT_STOPWORDS,
)

ProductCategory = Literal[*CATEGORIES]
TargetGender = Literal[*TARGET_GENDERS]
Metal = Literal[*METALS]
MetalPurity = Literal[*METAL_PURITIES]
Gemstone = Literal[*GEMSTONES]

_CHOICES = {
    "category": CATEGORIES,
    "target_gender": TARGET_GENDERS,
    "metal": METALS,
    "metal_purity": METAL_PURITIES,
}
_PRICE_EVIDENCE = re.compile(PRICE_EVIDENCE)


def _has_evidence(field: str, value: str, text: str) -> bool:
    pattern = EVIDENCE_PATTERNS[field].get(value)
    return bool(pattern and re.search(rf"\b(?:{pattern})\b", text))


def _has_soft_evidence(value: str, words: set[str]) -> bool:
    """Accept a style/occasion when one of its words (or stem) was used."""
    for token in re.findall(r"[a-z0-9]+", value.casefold()):
        if len(token) < MIN_SOFT_TOKEN_LENGTH or token in SOFT_STOPWORDS:
            continue
        stem = token[:SOFT_STEM_LENGTH]
        if any(word.startswith(stem) for word in words):
            return True
    return False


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
        return next(
            (
                choice
                for choice in _CHOICES[info.field_name]
                if choice.casefold() == value.casefold()
            ),
            value,
        )

    @field_validator("gemstones", mode="before")
    @classmethod
    def normalize_gemstone_case(cls, values: object) -> object:
        if not isinstance(values, list):
            return values
        return [
            next(
                (choice for choice in GEMSTONES if (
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

    def grounded_in(self, query: str) -> "QueryIntent":
        """Copy keeping only values the query supports."""
        text = query.casefold()
        words = set(re.findall(r"[a-z0-9]+", text))
        updates: dict[str, object] = {}
        for field in ("category", "target_gender", "metal", "metal_purity"):
            value = getattr(self, field)
            if value and not _has_evidence(field, value, text):
                updates[field] = None
        updates["gemstones"] = [
            value for value in self.gemstones if _has_evidence("gemstones", value, text)
        ]
        for field in ("styles", "occasion"):
            updates[field] = [
                value for value in getattr(self, field) if _has_soft_evidence(value, words)
            ]
        if not _PRICE_EVIDENCE.search(text):
            updates["min_price"] = updates["max_price"] = None
        elif self.min_price == 0:
            updates["min_price"] = None
        return self.model_copy(update=updates)

    def filled_from(self, other: "QueryIntent") -> "QueryIntent":
        """Keep own values; fill empty fields from ``other``."""
        updates: dict[str, object] = {}
        for field in ("category", "target_gender", "metal", "metal_purity"):
            if getattr(self, field) is None:
                updates[field] = getattr(other, field)
        for field in ("gemstones", "styles", "occasion"):
            if not getattr(self, field):
                updates[field] = list(getattr(other, field))
        if self.min_price is None and self.max_price is None:
            updates["min_price"], updates["max_price"] = other.min_price, other.max_price
        return QueryIntent.model_validate({**self.model_dump(), **updates})

    def without_soft_filters(self) -> "QueryIntent":
        """Drop styles and occasions, which rarely match catalog values exactly."""
        return self.model_copy(update={"styles": [], "occasion": []})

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
