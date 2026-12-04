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
    # Background removal for photos that are not studio shots; None turns it off
    image_cutout_model: str | None = "isnet-general-use"
    image_cutout_cache: str | None = "/app/data/cutouts"
    # Search only the detected category when the classifier is this sure
    image_category_confidence: float = 0.6
    # A second piece in the photo (e.g. earrings with a necklace) gets its own group
    image_piece_confidence: float = 0.7
    image_rerank_candidates: int = 60
    # Bonus (or penalty) per matching (or clashing) attribute, see evaluations/visual-similarity
    image_rerank_metal: float = 0.04
    image_rerank_stone: float = 0.03
    image_rerank_look: float = 0.03
    # Chat: how the store team can be reached, quoted when deferring policy questions
    store_contact: str = ""
    # Text search distance above which an unfiltered query is treated as off-catalog
    chat_relevance_max_distance: float = 0.85

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
