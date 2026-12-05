import asyncio

from sentence_transformers import SentenceTransformer

from app.domain.product import Product


class TextEmbeddingAgent:
    def __init__(self):
        self.model_name = "BAAI/bge-small-en-v1.5"
        self.embedding_model = None

        self.text_fields = [
            field
            for field in Product.model_fields
            if field not in {"product_id", "image_url", "attribute_sources"}
        ]

    async def load_model(self) -> None:
        self.embedding_model = await asyncio.to_thread(
            SentenceTransformer,
            self.model_name,
        )

    async def product_to_text(self, product: Product) -> str:
        parts = []

        for field in self.text_fields:
            value = getattr(product, field, None)

            if value is None:
                continue

            if isinstance(value, (list, tuple, set)):
                value = ", ".join(map(str, value))

            value = str(value).strip()

            if value and value.lower() not in {"nan", "none"}:
                parts.append(f"{field}: {value}")

        return " | ".join(parts)

    async def create_embeddings_from_text(self, text: str) -> list[float]:
        if not text or not text.strip():
            raise ValueError("Text cannot be empty.")

        if self.embedding_model is None:
            try:
                await self.load_model()
            except Exception as e:
                raise RuntimeError("Embedding model has not been loaded") from e

        embedding = await asyncio.to_thread(
            self.embedding_model.encode,
            text,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )

        return embedding.tolist()

    async def create_embeddings_from_product(
        self, product: Product
    ) -> list[float]:
        text = await self.product_to_text(product)
        return await self.create_embeddings_from_text(text)
