"""Builds the app's services once, from the clients opened at startup."""

from dataclasses import dataclass

from app.db import ChromaDB, MongoDB
from app.db.chroma.collections import ProductImagesCollection
from app.services.chat_service import ChatService
from app.services.image_search_service import ImageSearchService
from app.services.product_service import ProductService
from app.services.search_service import SearchService


@dataclass(frozen=True)
class Services:
    products: ProductService
    search: SearchService
    image_search: ImageSearchService
    chat: ChatService


def build_services(mongo: MongoDB, chroma: ChromaDB, images: ProductImagesCollection) -> Services:
    search = SearchService(mongo, chroma)
    image_search = ImageSearchService(mongo, images)
    return Services(
        products=ProductService(mongo, chroma, images),
        search=search,
        image_search=image_search,
        chat=ChatService(search, image_search),
    )
