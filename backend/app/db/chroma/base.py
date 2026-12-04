
"""Shared ChromaDB client lifecycle and collection helpers."""

import asyncio
import os
from typing import Any

import chromadb

class ChromaCollectionBase:
    """Base class for collections in ChromaDB."""

    def __init__(self) -> None:
        self._client: Any | None = None
        self._client_lock = asyncio.Lock()
        self.host = os.getenv("CHROMADB_HOST", "localhost")
        self.port = int(os.getenv("CHROMADB_PORT", "8001"))

    async def get_client(self) -> Any:
        if self._client is not None:
            return self._client
        async with self._client_lock:
            if self._client is None:
                self._client = await chromadb.AsyncHttpClient(
                    host=self.host,
                    port=self.port,
                )
        return self._client

    async def close(self) -> None:
        self._client = None

    async def ping(self) -> bool:
        await (await self.get_client()).heartbeat()
        return True

    async def _get_collection(self, name: str) -> Any:
        return await (await self.get_client()).get_or_create_collection(name=name)

    async def _add(
        self,
        collection: str,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]] | None = None,
    ) -> None:
        chroma_collection = await self._get_collection(collection)
        await chroma_collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    async def _upsert(
        self,
        collection: str,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]] | None = None,
    ) -> None:
        chroma_collection = await self._get_collection(collection)
        await chroma_collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    async def _update(
        self,
        collection: str,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]] | None = None,
    ) -> None:
        chroma_collection = await self._get_collection(collection)
        await chroma_collection.update(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    async def _get(
        self,
        collection: str,
        *,
        ids: list[str] | None = None,
        where: dict[str, Any] | None = None,
        limit: int | None = None,
        offset: int = 0,
        include: list[str] | None = None,
    ) -> dict[str, Any]:
        chroma_collection = await self._get_collection(collection)
        return await chroma_collection.get(
            ids=ids,
            where=where,
            limit=limit,
            offset=offset,
            include=include or ["documents", "metadatas"],
        )

    async def _delete(
        self,
        collection: str,
        *,
        ids: list[str] | None = None,
        where: dict[str, Any] | None = None,
    ) -> None:
        chroma_collection = await self._get_collection(collection)
        await chroma_collection.delete(ids=ids, where=where)

    async def _count(self, collection: str) -> int:
        chroma_collection = await self._get_collection(collection)
        return await chroma_collection.count()

    async def _query(
        self,
        collection: str,
        query_embeddings: list[list[float]],
        *,
        n_results: int = 5,
        where: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        chroma_collection = await self._get_collection(collection)
        return await chroma_collection.query(
            query_embeddings=query_embeddings,
            n_results=n_results,
            where=where,
        )
