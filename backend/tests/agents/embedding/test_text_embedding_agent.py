import threading

import pytest
import pytest_asyncio

from app.agents.embedding import TextEmbeddingAgent
from app.domain.product import Product


class FakeVector(list):
    def tolist(self):
        return list(self)


@pytest.mark.asyncio
async def test_model_load_runs_off_event_loop(monkeypatch):
    event_loop_thread = threading.get_ident()
    model_threads = []

    def create_model(model_name):
        model_threads.append(threading.get_ident())
        return object()

    monkeypatch.setattr(
        "app.agents.embedding.text_embedding_agent.SentenceTransformer",
        create_model,
    )
    agent = TextEmbeddingAgent()

    await agent.load_model()

    assert agent.embedding_model is not None
    assert model_threads[0] != event_loop_thread


@pytest.mark.asyncio
async def test_embedding_encode_runs_off_event_loop():
    event_loop_thread = threading.get_ident()
    model_threads = []

    class FakeModel:
        def encode(self, text, **kwargs):
            model_threads.append(threading.get_ident())
            return FakeVector([0.25, 0.75])

    agent = TextEmbeddingAgent()
    agent.embedding_model = FakeModel()

    assert await agent.create_embeddings_from_text("test jewellery") == [0.25, 0.75]
    assert model_threads[0] != event_loop_thread


@pytest_asyncio.fixture(scope="module")
async def embedding_agent():
    agent = TextEmbeddingAgent()
    await agent.load_model()
    return agent


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "product_data",
    [
        {
            "product_id": "512411vqns2a002ea005888",
            "name": "Brilliant Gold Bangle",
            "category": "Bangles",
            "target_gender": "Women",
            "metal": "Gold",
            "metal_purity": "22K",
            "gemstones": [],
            "styles": ["Bestsellers"],
            "occasion": ["Modern Wear"],
            "price": 410227.0,
            "size": "62.50 MM",
            "weight_grams": 24.76,
            "image_path": "Data/dataset/images/bangles/512411vqns2a002ea005888.jpg",
            "description": "Textured Bangle crafted in 22 Karat Yellow Gold",
        },
        {
            "product_id": "510115vlap2a002ja005498",
            "name": "Sparkling Contemporary Bangle",
            "category": "Bangles",
            "target_gender": "Women",
            "metal": "Gold",
            "metal_purity": "22K",
            "gemstones": [],
            "styles": ["Bestsellers"],
            "occasion": ["Casual Wear"],
            "price": 606933.0,
            "size": "55.00 MM",
            "weight_grams": 34.64,
            "image_path": "Data/dataset/images/bangles/510115vlap2a002ja005498.jpg",
            "description": (
                "Simple yet elegant contemporary style bangle crafted "
                "in 22 karat yellow gold with a glossy finish."
            ),
        },
        {
            "product_id": "50d5s2fcqraa2a3ia000001",
            "name": "Magnificent Sparkle Diamond Ring",
            "category": "Rings",
            "target_gender": "Women",
            "metal": "Gold",
            "metal_purity": "18K",
            "gemstones": ["Diamond"],
            "styles": ["Bestsellers"],
            "occasion": ["Casual Wear"],
            "price": 62407.0,
            "size": "18.80 MM",
            "weight_grams": 2.775,
            "image_path": "Data/dataset/images/rings/50d5s2fcqraa2a3ia000001.jpg",
            "description": (
                "18 Karat rose gold ring featuring natural diamonds "
                "in a crisp rectangular silhouette."
            ),
        },
        {
            "product_id": "50d6vdfamlaa262bd000002",
            "name": "Infinity Love Diamond Ring 2",
            "category": "Rings",
            "target_gender": "Women",
            "metal": "Gold",
            "metal_purity": "18K",
            "gemstones": ["Diamond"],
            "styles": ["Bestsellers"],
            "occasion": ["Modern"],
            "price": 36651.0,
            "size": "16.40 MM",
            "weight_grams": 1.708,
            "image_path": "Data/dataset/images/rings/50d6vdfamlaa262bd000002.jpg",
            "description": (
                "An infinity twist meets a glowing heart in this "
                "18 Karat rose gold diamond ring."
            ),
        },
    ],
)
async def test_create_embeddings_from_product(
    embedding_agent: TextEmbeddingAgent,
    product_data: dict,
):
    product = Product.model_validate(product_data)

    embedding = await embedding_agent.create_embeddings_from_product(product)
    print(f"Embedding for product {product.product_id}: {embedding}")
    assert isinstance(embedding, list)
    assert len(embedding) == 384
    assert all(isinstance(value, float) for value in embedding)
    assert all(value == value for value in embedding)  # No NaN values

