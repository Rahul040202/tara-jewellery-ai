"""Environment-backed application settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    mongodb_uri: str | None = None
    mongodb_database: str = "tara"
    chroma_path: str = "./chroma_data"
    chroma_collection: str = "products"
    ollama_base_url: str = "http://localhost:11434"
    # Non-thinking build; thinking-only models add 10-30s per reply.
    ollama_model: str = "qwen3:4b-instruct-2507-q4_K_M"
    ollama_timeout_seconds: float = 300.0
    # Keeps the model loaded; Ollama's default unloads it after 5 minutes.
    ollama_keep_alive: int | str = -1
    chat_reply_max_tokens: int = 320
    # Adds an LLM pass for styles/occasions (one extra model call per message).
    llm_intent_extraction: bool = False

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
