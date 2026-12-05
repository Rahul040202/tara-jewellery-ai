"""Endpoint dependencies: the services built at startup (see app.main)."""

from typing import Annotated

from fastapi import Depends
from starlette.requests import HTTPConnection

from app.core.container import Services
from app.services.chat_service import ChatService
from app.services.image_search_service import ImageSearchService
from app.services.product_service import ProductService
from app.services.search_service import SearchService


# HTTPConnection serves both HTTP requests and WebSockets
def get_services(connection: HTTPConnection) -> Services:
    return connection.app.state.services


def _products(connection: HTTPConnection) -> ProductService:
    return get_services(connection).products


def _search(connection: HTTPConnection) -> SearchService:
    return get_services(connection).search


def _image_search(connection: HTTPConnection) -> ImageSearchService:
    return get_services(connection).image_search


def _chat(connection: HTTPConnection) -> ChatService:
    return get_services(connection).chat


Products = Annotated[ProductService, Depends(_products)]
Search = Annotated[SearchService, Depends(_search)]
ImageSearch = Annotated[ImageSearchService, Depends(_image_search)]
Chat = Annotated[ChatService, Depends(_chat)]
