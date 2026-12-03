"""Find catalog products that look like an uploaded image."""

from app.core.config import settings
from app.db import MongoDB
from app.db.chroma.collections import ProductImagesCollection
from app.schemas.product import ImageMatch, ImageSearchResponse
from app.services.product_service import ProductService


class ImageSearchService:
    """Search Chroma image vectors and hydrate matches from MongoDB."""

    def __init__(self) -> None:
        self.mongo: MongoDB | None = None
        self.images: ProductImagesCollection | None = None

    async def search(
        self,
        image: bytes,
        *,
        limit: int = 12,
        category: str | None = None,
        min_similarity: float | None = None,
    ) -> ImageSearchResponse:
        if limit < 1:
            raise ValueError("limit must be positive")
        threshold = settings.image_min_similarity if min_similarity is None else min_similarity
        where = {"category": category.strip().lower()} if category else None

        images = self.images or ProductImagesCollection()
        mongo = self.mongo or MongoDB()
        try:
            agent = images.embedding_agent
            embedding = await agent.create_embedding_from_image(agent.load_image(image))
            probability, detected_category = await agent.classify(embedding)
            if probability < settings.image_jewellery_threshold:
                return ImageSearchResponse(is_jewellery=False, products=[])

            matches = await images.search_by_embedding(embedding, limit=limit, where=where)
            scores = {product_id: score for product_id, score in matches if score >= threshold}
            products = await mongo.get_products_by_ids(list(scores))
            return ImageSearchResponse(
                is_jewellery=True,
                detected_category=detected_category,
                products=[
                    ImageMatch.model_validate(
                        {
                            **ProductService._with_product_img_url(product).model_dump(),
                            "similarity": round(scores[product.product_id], 4),
                        }
                    )
                    for product in products
                ],
            )
        finally:
            if self.mongo is None:
                await mongo.close()
            if self.images is None:
                await images.close()


image_search_service = ImageSearchService()
