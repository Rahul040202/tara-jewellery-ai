"""Environment-backed application settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    mongodb_uri: str | None = None
    mongodb_database: str = "tara"
    chroma_path: str = "./chroma_data"
    chroma_collection: str = "products"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    ollama_timeout_seconds: float = 300.0

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
