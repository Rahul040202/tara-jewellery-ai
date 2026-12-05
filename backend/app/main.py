from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.agents.embedding import ImageEmbeddingAgent, TextEmbeddingAgent
from app.api.router import api_router
from app.core.exceptions import InvalidInputError
from app.db import ChromaDB, MongoDB
from app.db.image_store import image_store
from app.db.chroma.collections import ProductImagesCollection
from app.db.chroma.collections.product_images import COLLECTION_NAME as PRODUCT_IMAGES
from app.llm import load_model
from app.services.image_search_service import image_search_service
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
    image_agent = ImageEmbeddingAgent()
    await image_agent.load_model()
    app.state.chroma_images = ProductImagesCollection(image_agent)
    product_service.mongo = search_service.mongo = image_search_service.mongo = app.state.mongo
    product_service.chroma = search_service.chroma = app.state.chroma
    product_service.images = image_search_service.images = app.state.chroma_images

    try:
        await app.state.mongo.ensure_indexes()
        await app.state.chroma._get_collection("product_texts")
        await app.state.chroma_images._get_collection(PRODUCT_IMAGES)
        yield
    finally:
        await app.state.mongo.close()
        await app.state.chroma.close()
        await app.state.chroma_images.close()
        product_service.mongo = product_service.chroma = product_service.images = None
        image_search_service.mongo = image_search_service.images = None
        search_service.mongo = search_service.chroma = None
        app.state.text_embedding_agent = None


app = FastAPI(
    title="Tara Jewellery API",
    lifespan=lifespan,
)

@app.exception_handler(InvalidInputError)
async def invalid_input(request: Request, exc: InvalidInputError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": exc.detail})


@app.middleware("http")
async def revalidate_frontend(request: Request, call_next):
    # Make browsers pick up front-end changes instead of reusing stale copies
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.include_router(api_router, prefix="/api")
app.mount("/images", StaticFiles(directory=str(image_store.root), check_dir=False), name="product-images")

STATIC_ROOT = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_ROOT)), name="frontend-static")


@app.get("/", include_in_schema=False)
async def frontend() -> FileResponse:
    return FileResponse(STATIC_ROOT / "index.html")
