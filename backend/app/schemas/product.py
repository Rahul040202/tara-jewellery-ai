"""Validated product API schemas."""

from pathlib import PurePosixPath

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from app.models.product import Product


class ProductCreate(Product):
    """A product supplied for insertion into the catalog."""

    product_id: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def validate_product_fields(self) -> "ProductCreate":
        if not self.product_id.strip():
            raise ValueError("product_id cannot be blank")
        return self

    @field_validator("image_path")
    @classmethod
    def validate_image_reference(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if len(value) > 2048:
            raise ValueError("image_path must be at most 2048 characters")
        suffix = PurePosixPath(value.split("?", 1)[0]).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
            raise ValueError("image_path must reference a supported image file")
        return value


class ProductUpdate(BaseModel):
    """Fields that may be changed on an existing product."""

    model_config = ConfigDict(extra="allow")

    name: str | None = Field(default=None, min_length=1, max_length=300)
    category: str | None = Field(default=None, max_length=100)
    target_gender: str | None = None
    metal: str | None = None
    metal_purity: str | None = None
    gemstones: list[str] | None = None
    styles: list[str] | None = None
    occasion: list[str] | None = None
    price: float | None = Field(default=None, ge=0)
    size: str | None = None
    weight_grams: float | None = Field(default=None, ge=0)
    image_path: str | None = None
    description: str | None = None

    @model_validator(mode="after")
    def require_update_fields(self) -> "ProductUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one product field must be supplied")
        return self


ProductResponse = Product
