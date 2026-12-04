import threading
from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from app.agents.embedding import ImageEmbeddingAgent


class FakeMatrix(list):
    def tolist(self):
        return [list(row) for row in self]


def png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGBA", (16, 16), (255, 0, 0, 128)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_load_image_returns_rgb():
    image = ImageEmbeddingAgent.load_image(png_bytes())
    assert image.mode == "RGB"
    assert image.size == (16, 16)


def test_load_image_rejects_invalid_bytes():
    with pytest.raises(ValueError, match="Could not read image"):
        ImageEmbeddingAgent.load_image(b"not an image")


@pytest.mark.asyncio
async def test_model_load_runs_off_event_loop(monkeypatch):
    event_loop_thread = threading.get_ident()
    model_threads = []

    def create_model(model_name):
        model_threads.append(threading.get_ident())
        return object()

    monkeypatch.setattr(
        "app.agents.embedding.image_embedding_agent.create_model",
        lambda model_name, device: create_model(model_name),
    )
    agent = ImageEmbeddingAgent()
    await agent.load_model()

    assert agent.embedding_model is not None
    assert model_threads[0] != event_loop_thread


def test_create_model_picks_loader_by_name(monkeypatch):
    from app.agents.embedding import image_embedding_agent as module

    monkeypatch.setattr(module, "OpenClipEncoder", lambda name, device: ("open_clip", name))
    monkeypatch.setattr(module, "SentenceTransformer", lambda name, device=None: ("st", name))

    assert module.create_model("hf-hub:Marqo/marqo-fashionSigLIP") == ("open_clip", "hf-hub:Marqo/marqo-fashionSigLIP")
    assert module.create_model("clip-ViT-B-32") == ("st", "clip-ViT-B-32")


def test_default_model_comes_from_settings():
    from app.core.config import settings

    assert ImageEmbeddingAgent().model_name == settings.image_embedding_model


@pytest.mark.asyncio
async def test_encode_runs_off_event_loop_and_normalizes():
    event_loop_thread = threading.get_ident()
    calls = []

    class FakeModel:
        def encode(self, images, **kwargs):
            calls.append((threading.get_ident(), kwargs))
            return FakeMatrix([[0.6, 0.8]] * len(images))

    agent = ImageEmbeddingAgent()
    agent.embedding_model = FakeModel()
    image = ImageEmbeddingAgent.load_image(png_bytes())

    assert await agent.create_embeddings_from_images([image, image]) == [[0.6, 0.8]] * 2
    assert await agent.create_embedding_from_image(image) == [0.6, 0.8]
    assert calls[0][0] != event_loop_thread
    assert calls[0][1]["normalize_embeddings"] is True


@pytest.mark.asyncio
async def test_classify_scores_jewellery_and_category():
    from app.agents.embedding.image_embedding_agent import CATEGORY_PROMPTS

    class FakeModel:
        def encode(self, prompts, **kwargs):
            # Ring prompt on x, other jewellery prompts on z, everything else on y
            def vector(prompt):
                if prompt == CATEGORY_PROMPTS["rings"]:
                    return [1.0, 0.0, 0.0]
                if prompt.startswith("a photo of") and ("jewellery" in prompt or prompt in CATEGORY_PROMPTS.values()):
                    return [0.0, 0.0, 1.0]
                return [0.0, 1.0, 0.0]
            return np.array([vector(p) for p in prompts])

    agent = ImageEmbeddingAgent()
    agent.embedding_model = FakeModel()

    probability, category = await agent.classify([1.0, 0.0, 0.0])
    assert probability > 0.99
    assert category == "rings"

    probability, _ = await agent.classify([0.0, 1.0, 0.0])
    assert probability < 0.01


@pytest.mark.asyncio
async def test_empty_batch_skips_model():
    agent = ImageEmbeddingAgent()
    assert await agent.create_embeddings_from_images([]) == []
    assert agent.embedding_model is None


@pytest.mark.asyncio
async def test_zero_shot_scores_each_image_and_caches_prompts():
    encoded = []

    class FakeModel:
        logit_scale = 10.0

        def encode(self, prompts, **kwargs):
            encoded.append(tuple(prompts))
            return np.array([[1.0, 0.0], [0.0, 1.0]])

    agent = ImageEmbeddingAgent()
    agent.embedding_model = FakeModel()

    probabilities = await agent.zero_shot([[1.0, 0.0], [0.0, 1.0]], ["a", "b"])
    await agent.zero_shot([1.0, 0.0], ["a", "b"])

    assert probabilities.shape == (2, 2)
    assert probabilities[0, 0] > 0.99 and probabilities[1, 1] > 0.99
    assert encoded == [("a", "b")]
