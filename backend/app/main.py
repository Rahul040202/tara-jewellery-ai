from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.agents.embedding import TextEmbeddingAgent
from app.db.chroma.collections.product_texts import ProductTextsCollection
from app.db.mongo.collections.jewellery_products import JewelleryProductsCollection


@asynccontextmanager
async def lifespan(app: FastAPI):
    embedding_agent = TextEmbeddingAgent()
    await embedding_agent.load_model()
    app.state.text_embedding_agent = embedding_agent
    app.state.mongo_products = JewelleryProductsCollection()
    app.state.chroma_product_texts = ProductTextsCollection(embedding_agent)

    try:
        yield
    finally:
        await app.state.mongo_products.close()
        await app.state.chroma_product_texts.close()
        app.state.text_embedding_agent = None


app = FastAPI(
    title="Tara-AI API",
    lifespan=lifespan,
)

app.include_router(api_router, prefix="/api")
