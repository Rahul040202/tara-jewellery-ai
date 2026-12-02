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

# Words that justify each value; used to drop values the LLM made up.
_EVIDENCE: dict[str, dict[str, str]] = {
    "category": {
        "Bangles": r"bangles?|kadas?",
        "Bracelets": r"bracelets?",
        "Earrings": r"ear\s?rings?|studs?|jhumk(?:a|as|i|is)|hoops?|balis?",
        "Necklaces": r"necklaces?|chokers?|chains?|mangalsutras?",
        "Pendants": r"pendants?|lockets?",
        "Rings": r"rings?",
    },
    "target_gender": {
        "Women": r"women|woman|womens|ladies|lady|female|feminine|her|she|wife|"
        r"girlfriend|mother|mom|mum|sister|daughter|bride|fiancee",
        "Men": r"men|man|mens|gents|gentlemen|gentleman|male|masculine|him|he|"
        r"his|husband|boyfriend|father|dad|brother|son|groom|fiance",
        "Kids": r"kids?|child|children|baby|babies|toddlers?|boys?|girls?|"
        r"son|daughter",
        "Unisex": r"unisex|anyone|everyone|couples?",
    },
    "metal": {"Gold": r"gold|golden"},
    "metal_purity": {
        purity: rf"{purity[:-1]}\s*(?:k|kt|karats?|carats?|ct)"
        for purity in ("9K", "14K", "18K", "22K")
    },
    "gemstones": {
        "Diamond": r"diamonds?|solitaires?",
        "Stone": r"stones?|gems?|gemstones?|rub(?:y|ies)|emeralds?|sapphires?|"
        r"pearls?|polki|kundan|navratna",
    },
}
_PRICE_EVIDENCE = re.compile(
    r"\d|\b(?:lakhs?|lacs?|crores?|thousands?|hundreds?|budget|price|cost|cheap|"
    r"affordable|expensive|rupees?|rs|inr)\b|₹"
)
_SOFT_STOPWORDS = {"wear", "wears", "style", "styles", "occasion", "occasions", "look"}


def _has_evidence(field: str, value: str, text: str) -> bool:
    pattern = _EVIDENCE[field].get(value)
    return bool(pattern and re.search(rf"\b(?:{pattern})\b", text))


def _has_soft_evidence(value: str, words: set[str]) -> bool:
    """Accept a style/occasion when one of its words (or stem) was used."""
    for token in re.findall(r"[a-z0-9]+", value.casefold()):
        if len(token) < 4 or token in _SOFT_STOPWORDS:
            continue
        stem = token[:5]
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
