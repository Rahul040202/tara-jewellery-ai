import asyncio
from io import BytesIO
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener
from sentence_transformers import SentenceTransformer

from app.core.config import settings

register_heif_opener()

CATEGORY_PROMPTS = {
    "rings": "a photo of a ring",
    "earrings": "a photo of earrings",
    "necklaces": "a photo of a necklace",
    "pendants": "a photo of a pendant",
    "bangles": "a photo of a bangle",
    "bracelets": "a photo of a bracelet",
}
JEWELLERY_PROMPTS = ["a photo of jewellery", *CATEGORY_PROMPTS.values()]
OTHER_PROMPTS = [
    "a photo of a landscape",
    "an abstract wallpaper",
    "a photo of a person",
    "a photo of an animal",
    "a photo of food",
    "a screenshot",
    "a photo of a document",
    "a photo of a building",
    "a photo of a car",
    "a photo of furniture",
    "a photo of clothing",
    "a photo of a watch",
    "a colourful gradient background",
]


class OpenClipEncoder:
    """An open_clip model behind SentenceTransformer's encode() interface."""

    def __init__(self, model_name: str, device: str | None = None):
        import open_clip

        self.device = device or "cpu"
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(model_name, device=self.device)
        self.model.eval()
        self.tokenizer = open_clip.get_tokenizer(model_name)
        self.logit_scale = float(self.model.logit_scale.detach().exp())

    @torch.inference_mode()
    def encode(self, inputs: list, batch_size: int = 32, normalize_embeddings: bool = True, **_) -> np.ndarray:
        chunks = []
        for start in range(0, len(inputs), batch_size):
            batch = inputs[start : start + batch_size]
            if isinstance(batch[0], str):
                vectors = self.model.encode_text(self.tokenizer(batch).to(self.device))
            else:
                pixels = torch.stack([self.preprocess(image) for image in batch]).to(self.device)
                vectors = self.model.encode_image(pixels)
            if normalize_embeddings:
                vectors = torch.nn.functional.normalize(vectors, dim=-1)
            chunks.append(vectors.float().cpu().numpy())
        return np.vstack(chunks)


def create_model(model_name: str, device: str | None = None):
    # open_clip models are named "hf-hub:<repo>"; the rest load through sentence-transformers
    if model_name.startswith("hf-hub:"):
        return OpenClipEncoder(model_name, device)
    return SentenceTransformer(model_name, device=device)


class ImageEmbeddingAgent:
    def __init__(self, model_name: str | None = None, batch_size: int = 32, device: str | None = None):
        self.model_name = model_name or settings.image_embedding_model
        self.batch_size = batch_size
        self.device = device
        self.embedding_model = None
        self._prompt_embeddings: dict[tuple[str, ...], np.ndarray] = {}

    async def load_model(self) -> None:
        self.embedding_model = await asyncio.to_thread(create_model, self.model_name, self.device)

    @staticmethod
    def load_image(source: bytes | str | Path) -> Image.Image:
        """Open image bytes or a file path as an upright RGB image."""
        try:
            image = Image.open(BytesIO(source) if isinstance(source, bytes) else source)
            image.load()
        except (UnidentifiedImageError, OSError) as exc:
            raise ValueError("Could not read image") from exc
        return ImageOps.exif_transpose(image).convert("RGB")

    async def _ensure_model(self) -> None:
        if self.embedding_model is None:
            try:
                await self.load_model()
            except Exception as e:
                raise RuntimeError("Image embedding model has not been loaded") from e

    async def _encode_prompts(self, prompts: tuple[str, ...]) -> np.ndarray:
        if prompts not in self._prompt_embeddings:
            await self._ensure_model()
            self._prompt_embeddings[prompts] = await asyncio.to_thread(
                self.embedding_model.encode,
                list(prompts),
                normalize_embeddings=True,
                convert_to_numpy=True,
            )
        return self._prompt_embeddings[prompts]

    async def zero_shot(self, embeddings, prompts: list[str]) -> np.ndarray:
        """Softmax over the prompts for each image embedding, shape (images, prompts)."""
        matrix = np.asarray(await self._encode_prompts(tuple(prompts)))
        # The model's learned logit scale (~100 for CLIP)
        scale = getattr(self.embedding_model, "logit_scale", 100.0)
        logits = scale * np.atleast_2d(np.asarray(embeddings, dtype=np.float32)) @ matrix.T
        probabilities = np.exp(logits - logits.max(axis=1, keepdims=True))
        return probabilities / probabilities.sum(axis=1, keepdims=True)

    async def category_scores(self, embedding: list[float]) -> dict[str, float]:
        """Probability of each category, assuming the image shows jewellery."""
        probabilities = (await self.zero_shot(embedding, list(CATEGORY_PROMPTS.values())))[0]
        return dict(zip(CATEGORY_PROMPTS, map(float, probabilities)))

    async def classify(self, embedding: list[float]) -> tuple[float, str]:
        """Zero-shot probability that an image shows jewellery, and its likeliest category."""
        probabilities = (await self.zero_shot(embedding, JEWELLERY_PROMPTS + OTHER_PROMPTS))[0]
        jewellery = probabilities[: len(JEWELLERY_PROMPTS)]
        category = list(CATEGORY_PROMPTS)[int(jewellery[1:].argmax())]
        return float(jewellery.sum()), category

    async def create_embedding_from_image(self, image: Image.Image) -> list[float]:
        return (await self.create_embeddings_from_images([image]))[0]

    async def create_embeddings_from_images(
        self, images: list[Image.Image]
    ) -> list[list[float]]:
        if not images:
            return []

        await self._ensure_model()
        embeddings = await asyncio.to_thread(
            self.embedding_model.encode,
            images,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return embeddings.tolist()
