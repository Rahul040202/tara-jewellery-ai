"""Environment-backed application settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    mongodb_uri: str | None = None
    mongodb_database: str = "tara"
    chroma_path: str = "./chroma_data"
    chroma_collection: str = "products"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
