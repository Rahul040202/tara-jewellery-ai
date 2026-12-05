
"""MongoDB operations for jewellery products."""

import json
import logging
import re
from pathlib import Path
from typing import Any

from pymongo import UpdateOne
from pymongo.errors import OperationFailure

from app.db.mongo.base import MongoCollectionBase
from app.domain.product import Product


COLLECTION_NAME = "jewellery_products"
logger = logging.getLogger(__name__)


def _name_tokens(text: str) -> list[str]:
    """Lowercase word tokens with a light plural fold ("charms" -> "charm")."""
    return [
        token[:-1] if len(token) > 3 and token.endswith("s") and not token.endswith("ss") else token
        for token in re.findall(r"[a-z0-9]+", text.casefold())
    ]


class JewelleryProductsCollection(MongoCollectionBase):
    """CRUD operations keyed by the stable product_id field."""

    async def ensure_indexes(self) -> None:
        collection = self.database[COLLECTION_NAME]
        await collection.create_index("product_id", unique=True)
        await collection.create_index("category")
        await collection.create_index("price")
        await collection.create_index([("category", 1), ("price", 1)])
        await collection.create_index("metal")
        await collection.create_index("gemstones")
        await collection.create_index([("name", "text")], name="name_text")

    async def insert_product(self, product: Product) -> str:
        """Insert a new product; raise DuplicateKeyError if its ID exists."""
        if not product.product_id.strip():
            raise ValueError("Product must have a non-empty 'product_id'")

        document = product.model_dump(mode="json", exclude_none=True)
        return await self._insert_one(COLLECTION_NAME, document)

    async def upsert_product(self, product: Product) -> bool:
        """Insert or update a product identified by product_id."""
        if not product.product_id.strip():
            raise ValueError("Product must have a non-empty 'product_id'")

        document = product.model_dump(mode="json", exclude_none=True)

        return await self._upsert_one(
            COLLECTION_NAME,
            {"product_id": product.product_id},
            document,
        )

    async def upsert_products(self, products: list[Product]) -> int:
        """Bulk upsert products by product_id."""
        if not products:
            return 0

        ids = [product.product_id for product in products]
        if any(not product_id.strip() for product_id in ids):
            raise ValueError("Every product must have a non-empty 'product_id'")

        if len(ids) != len(set(ids)):
            raise ValueError("Input contains duplicate product IDs")

        collection = self.database[COLLECTION_NAME]

        operations = [
            UpdateOne(
                {"product_id": product.product_id},
                {
                    "$set": product.model_dump(
                        mode="json",
                        exclude_none=True,
                    )
                },
                upsert=True,
            )
            for product in products
        ]

        await collection.bulk_write(operations, ordered=False)
        return len(products)

    async def get_product(self, product_id: str) -> Product | None:
        """Retrieve one product by product_id."""
        document = await self._find_one(
            COLLECTION_NAME,
            {"product_id": product_id},
        )
        return Product.from_document(document) if document else None

    async def get_products(
        self,
        *,
        limit: int = 50,
        skip: int = 0,
        product_ids: list[str] | None = None,
        category: str | None = None,
        metal: str | None = None,
        metal_purity: str | None = None,
        target_gender: str | None = None,
        gemstone: str | None = None,
        style: str | None = None,
        gemstones: list[str] | None = None,
        styles: list[str] | None = None,
        occasion: str | list[str] | None = None,
        min_price: float | None = None,
        max_price: float | None = None,
        sort_by: str = "name",
        sort_order: int = 1,
    ) -> list[Product]:
        """Retrieve products using filters, pagination, and sorting."""
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        if skip < 0:
            raise ValueError("skip must be non-negative")
        if sort_order not in (1, -1):
            raise ValueError("sort_order must be 1 or -1")
        if min_price is not None and min_price < 0:
            raise ValueError("min_price must be non-negative")
        if max_price is not None and max_price < 0:
            raise ValueError("max_price must be non-negative")
        if (
            min_price is not None
            and max_price is not None
            and min_price > max_price
        ):
            raise ValueError("min_price cannot exceed max_price")

        allowed_sort_fields = {
            "name",
            "price",
            "category",
            "weight_grams",
        }
        if sort_by not in allowed_sort_fields:
            raise ValueError(f"Unsupported sort field: {sort_by}")

        query: dict[str, Any] = {}

        if product_ids is not None:
            if not product_ids:
                return []
            query["product_id"] = {"$in": product_ids}

        for field, value in (
            ("category", category),
            ("metal", metal),
            ("metal_purity", metal_purity),
            ("target_gender", target_gender),
        ):
            if value is not None:
                query[field] = value

        if gemstone is not None:
            query["gemstones"] = gemstone
        if style is not None:
            query["styles"] = style
        for field, values in (
            ("gemstones", gemstones),
            ("styles", styles),
            ("occasion", occasion),
        ):
            if isinstance(values, str):
                query[field] = values
            elif values:
                query[field] = {"$all": values}

        price_filter: dict[str, float] = {}
        if min_price is not None:
            price_filter["$gte"] = min_price
        if max_price is not None:
            price_filter["$lte"] = max_price
        if price_filter:
            query["price"] = price_filter

        cursor = (
            self.database[COLLECTION_NAME]
            .find(query)
            .sort([(sort_by, sort_order), ("product_id", 1)])
            .skip(skip)
            .limit(limit)
        )

        documents = [document async for document in cursor]
        return [Product.from_document(document) for document in documents]

    async def get_products_by_ids(
        self,
        product_ids: list[str],
    ) -> list[Product]:
        """Retrieve products in the same order as the supplied IDs."""
        if not product_ids:
            return []

        # Avoid MongoDB's $in result-order limitation.
        unique_ids = list(dict.fromkeys(product_ids))

        products = await self.get_products(
            limit=min(len(unique_ids), 500),
            product_ids=unique_ids,
        )

        by_id = {product.product_id: product for product in products}

        return [
            by_id[product_id]
            for product_id in product_ids
            if product_id in by_id
        ]

    async def find_products_named_in(
        self,
        text: str,
        *,
        limit: int = 3,
    ) -> list[Product]:
        """Products whose full name appears in ``text`` (every name word must match)."""
        message_tokens = set(_name_tokens(text))
        if len(message_tokens) < 2:
            return []
        try:
            cursor = (
                self.database[COLLECTION_NAME]
                .find(
                    {"$text": {"$search": text}},
                    {"score": {"$meta": "textScore"}},
                )
                .sort([("score", {"$meta": "textScore"})])
                .limit(25)
            )
            documents = [document async for document in cursor]
        except OperationFailure:
            logger.warning("Product name text index unavailable; skipping name lookup")
            return []

        matches: list[tuple[int, Product]] = []
        for document in documents:
            name_tokens = set(_name_tokens(document.get("name") or ""))
            if len(name_tokens) >= 2 and name_tokens <= message_tokens:
                document.pop("score", None)
                matches.append((len(name_tokens), Product.from_document(document)))
        # Longest name wins.
        matches.sort(key=lambda match: match[0], reverse=True)
        return [product for _, product in matches[:limit]]

    async def catalog_overview(
        self,
        *,
        samples_per_category: int = 2,
    ) -> list[dict[str, Any]]:
        """Per-category count, min/max price and sample products (bestsellers first)."""
        pipeline = [
            {"$match": {"category": {"$nin": [None, ""]}}},
            {
                "$addFields": {
                    "_bestseller": {
                        "$in": ["Bestsellers", {"$ifNull": ["$styles", []]}]
                    }
                }
            },
            {
                "$group": {
                    "_id": "$category",
                    "count": {"$sum": 1},
                    "min_price": {"$min": "$price"},
                    "max_price": {"$max": "$price"},
                    "samples": {
                        "$topN": {
                            "n": samples_per_category,
                            "sortBy": {"_bestseller": -1, "product_id": 1},
                            "output": "$$ROOT",
                        }
                    },
                }
            },
            {"$sort": {"count": -1, "_id": 1}},
        ]
        overview = []
        async for group in self.database[COLLECTION_NAME].aggregate(pipeline):
            samples = []
            for document in group["samples"]:
                document.pop("_bestseller", None)
                samples.append(Product.from_document(document))
            overview.append(
                {
                    "category": group["_id"],
                    "count": group["count"],
                    "min_price": group["min_price"],
                    "max_price": group["max_price"],
                    "samples": samples,
                }
            )
        return overview

    async def update_product(
        self,
        product_id: str,
        updates: dict[str, Any],
    ) -> bool:
        """Update selected fields without inserting a missing product."""
        updates = {
            key: value
            for key, value in updates.items()
            if key not in {"_id", "product_id"}
        }

        if not updates:
            return False

        current = await self.get_product(product_id)
        if current is None:
            return False

        merged = current.model_dump(exclude_none=True)
        merged.update(updates)

        # Validate the complete updated product before writing.
        validated = Product.model_validate(merged)

        return await self._update_one(
            COLLECTION_NAME,
            {"product_id": product_id},
            validated.model_dump(mode="json", exclude_none=True),
        )

    async def delete_product(self, product_id: str) -> bool:
        """Delete one product by product_id."""
        return await self._delete_one(
            COLLECTION_NAME,
            {"product_id": product_id},
        )

    async def delete_products(self, product_ids: list[str]) -> int:
        """Delete multiple products; return the number deleted."""
        if not product_ids:
            return 0

        result = await self.database[COLLECTION_NAME].delete_many(
            {"product_id": {"$in": product_ids}}
        )
        return result.deleted_count

    async def count_products(
        self,
        *,
        category: str | None = None,
    ) -> int:
        """Count all products or products in a category."""
        query = {"category": category} if category is not None else {}

        return await self.database[COLLECTION_NAME].count_documents(query)

    async def import_json(self, file_path: str | Path) -> int:
        """Import a JSON product dataset idempotently."""
        path = Path(file_path)

        with path.open("r", encoding="utf-8") as file:
            payload = json.load(file)

        # Support a JSON array or {"products": [...]}.
        if isinstance(payload, dict):
            payload = payload.get("products")

        if not isinstance(payload, list):
            raise ValueError(
                "JSON must contain an array of products or a "
                "{'products': [...]} object"
            )

        products = [Product.model_validate(item) for item in payload]

        ids = [product.product_id for product in products]

        if any(not product_id.strip() for product_id in ids):
            raise ValueError("Every product must have a non-empty 'product_id'")

        if len(ids) != len(set(ids)):
            raise ValueError("JSON contains duplicate product IDs")

        await self.ensure_indexes()
        return await self.upsert_products(products)
