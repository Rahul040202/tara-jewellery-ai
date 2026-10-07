"""Typed, validated settings for the scraper."""

import os
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class CategoryConfig(BaseModel):
    label: str
    url: str


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SCRAPER_", env_nested_delimiter="__", extra="forbid")

    base_url: str = os.getenv("SCRAPER_BASE_URL", "https://www.example.com")    
    categories: list[CategoryConfig] = Field(default_factory=lambda: [
        CategoryConfig(label="Rings", url="{base_url}/shop/rings?lang=en_IN"),
        CategoryConfig(label="Earrings", url="{base_url}/shop/earring?lang=en_IN"),
        CategoryConfig(label="Necklaces", url="{base_url}/shop/necklaces?lang=en_IN"),
        CategoryConfig(label="Bangles", url="{base_url}/shop/bangles?lang=en_IN"),
        CategoryConfig(label="Bracelets", url="{base_url}/shop/bracelets?lang=en_IN"),
        CategoryConfig(label="Pendants", url="{base_url}/shop/pendants?lang=en_IN"),
    ], min_length=1)

    page_size: int = Field(default=24, gt=0)
    max_pages_per_category: int = Field(default=65, gt=0)
    max_products_per_category: int | None = Field(default=500, gt=0)

    min_delay_seconds: float = Field(default=1.0, ge=0)
    max_delay_seconds: float = Field(default=2.5, ge=0)
    request_timeout_seconds: int = Field(default=20, gt=0)

    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
    accept_language: str = "en-IN,en;q=0.9"
    accept: str = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"

    output_dir: Path = Path("data/dataset")
    images_dir: Path = output_dir / "images"
    csv_filename: str = "jewellery_products.csv"
    json_filename: str = "jewellery_products.json"

    download_images: bool = True
    image_download_timeout_seconds: int = Field(default=20, gt=0)

    @field_validator("base_url")
    @classmethod
    def _has_scheme(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        return v.rstrip("/")

    @model_validator(mode="after")
    def _delay_range_valid(self) -> "Settings":
        if self.max_delay_seconds < self.min_delay_seconds:
            raise ValueError("max_delay_seconds must be >= min_delay_seconds")
        return self

    @property
    def csv_path(self) -> Path:
        return self.output_dir / self.csv_filename

    @property
    def json_path(self) -> Path:
        return self.output_dir / self.json_filename

    @property
    def request_headers(self) -> dict:
        return {"User-Agent": self.user_agent, "Accept-Language": self.accept_language, "Accept": self.accept}


def get_settings() -> Settings:
    return Settings()