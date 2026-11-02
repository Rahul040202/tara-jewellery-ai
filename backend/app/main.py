from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agents.embedding import TextEmbeddingAgent
from app.api.router import api_router
from app.api.endpoints.helper import IMAGE_ROOT
from app.db import ChromaDB, MongoDB
from app.llm import load_model
from app.services.product_service import product_service
from app.services.search_service import search_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    await load_model()
    embedding_agent = TextEmbeddingAgent()
    await embedding_agent.load_model()
    app.state.text_embedding_agent = embedding_agent
    app.state.mongo = MongoDB()
    app.state.chroma = ChromaDB(embedding_agent)
    product_service.mongo = search_service.mongo = app.state.mongo
    product_service.chroma = search_service.chroma = app.state.chroma

    try:
        await app.state.mongo.ensure_indexes()
        await app.state.chroma._get_collection("product_texts")
        yield
    finally:
        await app.state.mongo.close()
        await app.state.chroma.close()
        product_service.mongo = product_service.chroma = None
        search_service.mongo = search_service.chroma = None
        app.state.text_embedding_agent = None


app = FastAPI(
    title="Tara-AI API",
    lifespan=lifespan,
)

app.include_router(api_router, prefix="/api")
app.mount("/images", StaticFiles(directory=str(IMAGE_ROOT), check_dir=False), name="product-images")

STATIC_ROOT = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_ROOT)), name="frontend-static")


@app.get("/", include_in_schema=False)
async def frontend() -> FileResponse:
    return FileResponse(STATIC_ROOT / "index.html")
