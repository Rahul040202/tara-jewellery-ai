"""Shared MongoDB client lifecycle and collection helpers."""

from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import settings


class MongoCollectionBase:
    """Base class for collections in the configured product database.
    """

    def __init__(self) -> None:
        self._client: AsyncIOMotorClient | None = None

    @property
    def database(self) -> AsyncIOMotorDatabase:
        if not settings.mongodb_uri:
            raise RuntimeError("MONGODB_URI is not configured")
        if self._client is None:
            self._client = AsyncIOMotorClient(settings.mongodb_uri)
        return self._client[settings.mongodb_database]

    async def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    async def ping(self) -> bool:
        await self.database.command("ping")
        return True

    async def _insert_one(self, collection: str, document: dict[str, Any]) -> str:
        result = await self.database[collection].insert_one(document)
        return str(result.inserted_id)

    async def _upsert_one(
        self, collection: str, filter: dict[str, Any], document: dict[str, Any]
    ) -> bool:
        result = await self.database[collection].update_one(
            filter, {"$set": document}, upsert=True
        )
        return result.upserted_id is not None or result.modified_count > 0

    async def _update_one(
        self, collection: str, filter: dict[str, Any], document: dict[str, Any]
    ) -> bool:
        result = await self.database[collection].update_one(
            filter, {"$set": document}, upsert=False
        )
        return result.matched_count > 0

    async def _find_one(
        self, collection: str, filter: dict[str, Any]
    ) -> dict[str, Any] | None:
        return await self.database[collection].find_one(filter)

    async def _find_many(
        self,
        collection: str,
        filter: dict[str, Any] | None = None,
        *,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        cursor = self.database[collection].find(filter or {}).limit(limit)
        return [document async for document in cursor]

    async def _delete_one(self, collection: str, filter: dict[str, Any]) -> bool:
        result = await self.database[collection].delete_one(filter)
        return result.deleted_count > 0

