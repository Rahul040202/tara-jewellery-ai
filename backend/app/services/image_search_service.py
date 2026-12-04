"""Find catalog products that look like an uploaded image or a catalog piece."""

import asyncio

from app.agents.embedding.image_preprocessing import cut_out, pieces
from app.core.config import settings
from app.db import MongoDB
from app.db.chroma.collections import ProductImagesCollection
from app.models.product import Product
from app.schemas.product import ImageMatch, ImageMatchGroup, ImageSearchResponse, SimilarProductsResponse
from app.services.attribute_extraction import LOOK_PROMPTS, colours_from_cutout, look_from_image
from app.services.product_service import ProductService
from app.services.visual_rerank import query_attributes, rerank

ALL_CATEGORIES = "all"
MAX_GROUPS = 2
GROUP_LIMIT = 6


def _match(product: Product, similarity: float) -> ImageMatch:
    return ImageMatch.model_validate(
        {**ProductService._with_product_img_url(product).model_dump(), "similarity": round(similarity, 4)}
    )


class ImageSearchService:
    """Search Chroma image vectors, hydrate matches from MongoDB and re-rank by attributes."""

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
        """category: None picks the detected one when sure, "all" searches everything."""
        if limit < 1:
            raise ValueError("limit must be positive")
        threshold = settings.image_min_similarity if min_similarity is None else min_similarity

        images = self.images or ProductImagesCollection()
        mongo = self.mongo or MongoDB()
        try:
            agent = images.embedding_agent
            cutout = await asyncio.to_thread(cut_out, agent.load_image(image))
            parts = await asyncio.to_thread(pieces, cutout)
            embedding, *part_embeddings = await agent.create_embeddings_from_images([cutout.image, *parts])

            probability, detected = await agent.classify(embedding)
            if probability < settings.image_jewellery_threshold:
                return ImageSearchResponse(is_jewellery=False, products=[])

            if category == ALL_CATEGORIES:
                applied = None
            elif category:
                applied = category.strip().lower()
            else:
                confidence = (await agent.category_scores(embedding))[detected]
                applied = detected if confidence >= settings.image_category_confidence else None

            colours = colours_from_cutout(cutout) or {}
            look = look_from_image((await agent.zero_shot(embedding, list(LOOK_PROMPTS.values())))[0])
            query = query_attributes(colours.get("metal_colors", []), colours.get("stone_colors", []), look)

            products = await self._ranked(images, mongo, embedding, query, applied, limit, threshold)
            groups = await self._piece_groups(
                images, mongo, part_embeddings, query, {applied or detected}, threshold
            )
            return ImageSearchResponse(
                is_jewellery=True,
                detected_category=detected,
                applied_category=applied,
                attributes={field: sorted(values) for field, values in query.items() if values},
                products=products,
                groups=groups,
            )
        finally:
            await self._close(mongo, images)

    async def similar(self, product_id: str, *, limit: int = 12) -> SimilarProductsResponse | None:
        """Pieces that look like a catalog product, in its category; None when it is unknown."""
        if limit < 1:
            raise ValueError("limit must be positive")
        images = self.images or ProductImagesCollection()
        mongo = self.mongo or MongoDB()
        try:
            product = await mongo.get_product(product_id)
            if product is None:
                return None
            ids, matrix, _ = await images.get_embeddings([product_id])
            if not ids:
                return SimilarProductsResponse(product_id=product_id, products=[])
            query = query_attributes(product.metal_colors, product.stone_colors, product.look)
            category = (product.category or "").strip().lower() or None
            products = await self._ranked(
                images, mongo, matrix[0].tolist(), query, category, limit, settings.image_min_similarity,
                exclude={product_id},
            )
            return SimilarProductsResponse(product_id=product_id, products=products)
        finally:
            await self._close(mongo, images)

    @staticmethod
    async def _ranked(
        images: ProductImagesCollection,
        mongo: MongoDB,
        embedding: list[float],
        query: dict[str, set[str]],
        category: str | None,
        limit: int,
        threshold: float,
        exclude: set[str] = frozenset(),
    ) -> list[ImageMatch]:
        where = {"category": category} if category else None
        candidates = max(limit, settings.image_rerank_candidates) + len(exclude)
        matches = await images.search_by_embedding(embedding, limit=candidates, where=where)
        # The floor applies to raw similarity, so re-ranking cannot lift a weak match
        scores = {pid: score for pid, score in matches if score >= threshold and pid not in exclude}
        products = await mongo.get_products_by_ids(list(scores))
        ranked = rerank([(product, scores[product.product_id]) for product in products], query)
        return [_match(product, similarity) for product, similarity in ranked[:limit]]

    async def _piece_groups(
        self,
        images: ProductImagesCollection,
        mongo: MongoDB,
        part_embeddings: list[list[float]],
        query: dict[str, set[str]],
        seen: set[str],
        threshold: float,
    ) -> list[ImageMatchGroup]:
        """A group for each other kind of piece in the photo, e.g. the earrings in a necklace set."""
        groups = []
        for part in part_embeddings:
            scores = await images.embedding_agent.category_scores(part)
            category = max(scores, key=scores.get)
            if category in seen or scores[category] < settings.image_piece_confidence:
                continue
            seen.add(category)
            products = await self._ranked(images, mongo, part, query, category, GROUP_LIMIT, threshold)
            if products:
                groups.append(ImageMatchGroup(category=category, products=products))
            if len(groups) == MAX_GROUPS:
                break
        return groups

    async def _close(self, mongo: MongoDB, images: ProductImagesCollection) -> None:
        if self.mongo is None:
            await mongo.close()
        if self.images is None:
            await images.close()


image_search_service = ImageSearchService()
