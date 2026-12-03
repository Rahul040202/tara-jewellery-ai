"""Top-level API router."""

from fastapi import APIRouter

from app.api.endpoints.chat import router as chat_router
from app.api.endpoints.products import router as products_router
from app.api.endpoints.recommendations import router as recommendations_router
from app.api.endpoints.search import router as search_router

api_router = APIRouter()
api_router.include_router(products_router)
api_router.include_router(chat_router)
api_router.include_router(recommendations_router)
api_router.include_router(search_router)
