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
    LOOKS,
    METAL_COLOURS,
    METAL_PURITIES,
    METALS,
    STONE_COLOURS,
    STONE_TYPES,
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
MetalColour = Literal[*METAL_COLOURS]
StoneType = Literal[*STONE_TYPES]
StoneColour = Literal[*STONE_COLOURS]
Look = Literal[*LOOKS]
Sort = Literal["price_asc", "price_desc", "weight_asc", "weight_desc"]
Clearable = Literal["price", "category", "gender", "metal", "stones", "all"]
# Fields reset by each "clear" value
_CLEARS = {
    "price": ("min_price", "max_price"),
    "category": ("category", "categories"),
    "gender": ("target_gender",),
    "metal": ("metal_purity", "metal_colours"),
    "stones": ("gemstones", "stone_types", "stone_colours", "exclude_gemstones"),
}
# A shopper asking for men's or women's pieces will take unisex ones too
_WITH_UNISEX = {"Men", "Women"}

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
    metal: Metal | None = Field(default=None, description="Metal type or colour")
    metal_purity: MetalPurity | None = Field(default=None, description="Metal purity")
    gemstones: list[Gemstone] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)
    occasion: list[str] = Field(default_factory=list)
    min_price: float | None = Field(default=None, ge=0)
    max_price: float | None = Field(default=None, ge=0)
    categories: list[ProductCategory] = Field(
        default_factory=list, description="Several categories, any of them (e.g. earrings and necklaces)"
    )
    metal_colours: list[MetalColour] = Field(default_factory=list, description="Gold colour, any of them")
    stone_types: list[StoneType] = Field(default_factory=list, description="Named stones, any of them")
    stone_colours: list[StoneColour] = Field(default_factory=list, description="Stone colours, any of them")
    look: Look | None = Field(default=None, description="Traditional or modern design")
    min_weight: float | None = Field(default=None, ge=0, description="Grams")
    max_weight: float | None = Field(default=None, ge=0, description="Grams")
    sort: Sort | None = Field(default=None, description="Order results by price or weight")
    exclude_gemstones: list[Gemstone] = Field(default_factory=list, description="Gemstones the customer does not want")
    # Not filters: metals the catalog does not carry, and filters this message resets
    unavailable: list[str] = Field(default_factory=list)
    clear: list[Clearable] = Field(default_factory=list)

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

    def merged_with(self, previous: "QueryIntent") -> "QueryIntent":
        """This message's filters on top of the conversation's: new values win, exclusions and clears remove old ones."""
        data = previous.model_dump()
        for field, value in self.model_dump().items():
            if value not in (None, []):
                data[field] = value
        if self.category or self.categories:
            data["category"], data["categories"] = self.category, list(self.categories)
        if self.min_price is not None or self.max_price is not None:
            data["min_price"], data["max_price"] = self.min_price, self.max_price
        if self.min_weight is not None or self.max_weight is not None:
            data["min_weight"], data["max_weight"] = self.min_weight, self.max_weight
        data["gemstones"] = [g for g in data["gemstones"] if g not in self.exclude_gemstones]
        data["exclude_gemstones"] = [g for g in data["exclude_gemstones"] if g not in self.gemstones]
        data["unavailable"], data["clear"] = list(self.unavailable), []
        for name in self.clear:
            fields = [f for group in _CLEARS.values() for f in group] if name == "all" else _CLEARS[name]
            for field in fields:
                data[field] = [] if isinstance(data[field], list) else None
            if name == "all":
                data.update(styles=[], occasion=[], look=None, sort=None, min_weight=None, max_weight=None)
        return QueryIntent.model_validate(data)

    @classmethod
    def from_filters(cls, filters: dict[str, object] | None) -> "QueryIntent":
        """Filters sent back by the page; unknown or invalid values are dropped."""
        known = {key: value for key, value in (filters or {}).items() if key in cls.model_fields}
        try:
            return cls.model_validate(known)
        except ValueError:
            return cls()

    def as_filters(self) -> dict[str, object]:
        """The applied filters, for the page to send back with the next message."""
        return self.model_dump(exclude_defaults=True, exclude={"unavailable", "clear"})

    def has_filters(self) -> bool:
        return self.to_chroma_where() is not None

    def without_soft_filters(self) -> "QueryIntent":
        """Drop styles, occasions and look, which are matched loosely."""
        return self.model_copy(update={"styles": [], "occasion": [], "look": None})

    def to_chroma_where(self) -> dict[str, object] | None:
        """Build a Chroma metadata filter from the extracted product attributes."""
        conditions: list[dict[str, object]] = []
        if self.categories:
            conditions.append({"category": {"$in": list(self.categories)}})
        elif self.category:
            conditions.append({"category": {"$eq": self.category}})
        if self.target_gender in _WITH_UNISEX:
            conditions.append({"target_gender": {"$in": [self.target_gender, "Unisex"]}})
        elif self.target_gender:
            conditions.append({"target_gender": {"$eq": self.target_gender}})
        for field in ("metal", "metal_purity", "look"):
            value = getattr(self, field)
            if value:
                conditions.append({field: {"$eq": value}})

        # Each named value must be there...
        for field in ("gemstones", "styles", "occasion"):
            for value in getattr(self, field):
                conditions.append({field: {"$contains": value}})
        # ...while several colours or stones mean any of them
        for field in ("metal_colours", "stone_types", "stone_colours"):
            options = [{field: {"$contains": value}} for value in getattr(self, field)]
            if options:
                conditions.append(options[0] if len(options) == 1 else {"$or": options})
        for value in self.exclude_gemstones:
            conditions.append({"gemstones": {"$not_contains": value}})

        for field, low, high in (("price", self.min_price, self.max_price), ("weight_grams", self.min_weight, self.max_weight)):
            if low is not None:
                conditions.append({field: {"$gte": low}})
            if high is not None:
                conditions.append({field: {"$lte": high}})

        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def matches(self, product) -> bool:
        """The same filter as to_chroma_where, checked against a product."""
        def same(a, b) -> bool:
            return (a or "").casefold() == (b or "").casefold()

        categories = self.categories or ([self.category] if self.category else [])
        if categories and not any(same(product.category, c) for c in categories):
            return False
        if self.target_gender:
            allowed = {self.target_gender, "Unisex"} if self.target_gender in _WITH_UNISEX else {self.target_gender}
            if not any(same(product.target_gender, g) for g in allowed):
                return False
        for field in ("metal", "metal_purity", "look"):
            if getattr(self, field) and not same(getattr(product, field, None), getattr(self, field)):
                return False
        for field in ("gemstones", "styles", "occasion"):
            actual = {value.casefold() for value in getattr(product, field, [])}
            if any(value.casefold() not in actual for value in getattr(self, field)):
                return False
        for field in ("metal_colours", "stone_types", "stone_colours"):
            wanted = getattr(self, field)
            if wanted and not set(wanted) & set(getattr(product, field, [])):
                return False
        if set(self.exclude_gemstones) & set(product.gemstones):
            return False
        for value, low, high in (
            (product.price, self.min_price, self.max_price),
            (product.weight_grams, self.min_weight, self.max_weight),
        ):
            if (low is not None or high is not None) and value is None:
                return False
            if (low is not None and value < low) or (high is not None and value > high):
                return False
        return True
