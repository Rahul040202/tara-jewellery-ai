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
    image_root: str = "/app/data/images"
    # Chosen in evaluations/image-embedding-model; changing it needs a re-index (--db images --reset)
    image_embedding_model: str = "hf-hub:Marqo/marqo-fashionSigLIP"
    image_min_similarity: float = 0.65
    image_jewellery_threshold: float = 0.5

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
