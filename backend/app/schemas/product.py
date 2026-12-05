"""Request and response models for product API operations."""

from typing import Any

from fastapi import UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.domain.product import Product


class ProductSchema(BaseModel):
    product_id: str
    name: str | None = None
    category: str | None = None
    target_gender: str | None = None
    metal: str | None = None
    metal_purity: str | None = None
    gemstones: list[str] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)
    occasion: list[str] = Field(default_factory=list)
    price: float | None = None
    size: str | None = None
    weight_grams: float | None = None
    description: str | None = None
    metal_colours: list[str] = Field(default_factory=list)
    stone_types: list[str] = Field(default_factory=list)
    stone_colours: list[str] = Field(default_factory=list)
    look: str | None = None


class ProductCreateRequest(ProductSchema):
    """Fields supplied when adding a product."""


class ProductImportRequest(BaseModel):
    """Workbook and image archive used for a bulk import."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    excel_file: UploadFile
    images_zip: UploadFile


class ProductUpdateRequest(BaseModel):
    """Fields that may be changed on an existing product."""

    model_config = ConfigDict(extra="allow")

    name: str | None = None
    category: str | None = None
    target_gender: str | None = None
    metal: str | None = None
    metal_purity: str | None = None
    gemstones: list[str] | None = None
    styles: list[str] | None = None
    occasion: list[str] | None = None
    price: float | None = None
    size: str | None = None
    weight_grams: float | None = None
    description: str | None = None
    metal_colours: list[str] | None = None
    stone_types: list[str] | None = None
    stone_colours: list[str] | None = None
    look: str | None = None


class ProductDeleteRequest(BaseModel):
    product_ids: list[str] = Field(description="List of product IDs to delete")


class ProductGetByIdRequest(BaseModel):
    product_id: str = Field(description="Product ID to retrieve")


class ProductListRequest(BaseModel):
    limit: int = Field(default=50, ge=1, le=500)
    skip: int = Field(default=0, ge=0)
    category: str | None = None
    metal: str | None = None
    purity: str | None = None
    target_gender: str | None = None
    gemstones: list[str] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)
    occasion: list[str] = Field(default_factory=list)
    min_price: float | None = Field(default=None, ge=0)
    max_price: float | None = Field(default=None, ge=0)
    sort_by: str = Field(default="name", pattern="^(name|price|category|weight_grams)$")
    sort_order: int = Field(default=1, ge=-1, le=1)


class ProductCreateResponse(BaseModel):
    product_id: str
    created: bool


class ProductUpdateResponse(BaseModel):
    product: Product


class ProductGetByIdResponse(Product):
    pass


class ProductListResponse(BaseModel):
    products: list[Product]


class ProductDeleteResponse(BaseModel):
    deleted: int
    product_ids: list[str]


class ProductImportResponse(BaseModel):
    imported: bool
    products: list[Product] | None = None


class ImageMatch(Product):
    similarity: float = Field(description="Cosine similarity to the uploaded image (0 to 1)")


class ImageMatchGroup(BaseModel):
    category: str
    products: list[ImageMatch]


class ImageSearchResponse(BaseModel):
    is_jewellery: bool = Field(description="False when the upload does not look like jewellery")
    detected_category: str | None = Field(default=None, description="Likeliest category of the uploaded piece")
    applied_category: str | None = Field(default=None, description="Category the results were limited to")
    attributes: dict[str, list[str]] = Field(
        default_factory=dict, description="Metal colour, stone colour and look seen in the photo"
    )
    products: list[ImageMatch]
    groups: list[ImageMatchGroup] = Field(
        default_factory=list, description="Matches for other pieces in the photo, e.g. earrings with a necklace"
    )


class SimilarProductsResponse(BaseModel):
    product_id: str
    products: list[ImageMatch]


class MatchingSetGroup(BaseModel):
    category: str
    products: list[ImageMatch]


class MatchingSetResponse(BaseModel):
    product_id: str | None = None
    anchor_category: str | None = None
    available_categories: list[str] = Field(default_factory=list)
    groups: list[MatchingSetGroup] = Field(default_factory=list)


class ProductSearchRequest(BaseModel):
    """The next page of a chat search: same text and filters, without the pieces already shown."""

    query: str = Field(min_length=1, max_length=1000)
    filters: dict[str, Any] = Field(default_factory=dict)
    exclude_ids: list[str] = Field(default_factory=list, max_length=500)
    limit: int = Field(default=9, ge=1, le=50)


class ProductSearchResponse(BaseModel):
    products: list[Product]
