"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.router import api_router

app = FastAPI(title="Tara-AI API")
app.include_router(api_router, prefix="/api")
