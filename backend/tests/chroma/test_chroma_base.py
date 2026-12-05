
"""Tests for shared ChromaDB client and collection helpers."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.db import ChromaDB


@pytest.fixture
def chroma():
    return ChromaDB()


@pytest.fixture
def mock_collection():
    collection = MagicMock()
    collection.add = AsyncMock()
    collection.upsert = AsyncMock()
    collection.update = AsyncMock()
    collection.get = AsyncMock(return_value={"ids": [], "documents": [], "metadatas": []})
    collection.delete = AsyncMock()
    collection.count = AsyncMock(return_value=3)
    collection.query = AsyncMock(return_value={"ids": [["p1"]]})
    return collection


@pytest.fixture
def mock_client(mock_collection):
    client = MagicMock()
    client.get_or_create_collection = AsyncMock(return_value=mock_collection)
    client.heartbeat = AsyncMock()
    client.close = AsyncMock()
    return client


@pytest.mark.asyncio
async def test_get_client_creates_client_once(chroma, mock_client, monkeypatch):
    monkeypatch.delenv("CHROMADB_HOST", raising=False)
    monkeypatch.delenv("CHROMADB_PORT", raising=False)
    chroma = ChromaDB()

    with patch(
        "app.db.chroma.base.chromadb.AsyncHttpClient",
        new_callable=AsyncMock,
    ) as factory:
        factory.return_value = mock_client

        first = await chroma.get_client()
        second = await chroma.get_client()

        assert first is second
        factory.assert_awaited_once_with(host="localhost", port=8001)


@pytest.mark.asyncio
async def test_get_client_uses_environment_variables():
    with patch.dict("os.environ", {"CHROMADB_HOST": "chromadb", "CHROMADB_PORT": "8000"}):
        chroma = ChromaDB()

    assert chroma.host == "chromadb"
    assert chroma.port == 8000


@pytest.mark.asyncio
async def test_close_clears_client(chroma, mock_client):
    chroma._client = mock_client

    await chroma.close()

    assert chroma._client is None


@pytest.mark.asyncio
async def test_ping(chroma, mock_client):
    chroma._client = mock_client

    assert await chroma.ping() is True
    mock_client.heartbeat.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_collection(chroma, mock_client, mock_collection):
    chroma._client = mock_client

    result = await chroma._get_collection("products")

    assert result is mock_collection
    mock_client.get_or_create_collection.assert_awaited_once_with(name="products")


@pytest.mark.asyncio
async def test_add(chroma, mock_client, mock_collection):
    chroma._client = mock_client
    embeddings = [[0.1, 0.2, 0.3]]

    await chroma._add("products", ["p1"], embeddings, ["Gold ring"], [{"category": "Rings"}])

    mock_collection.add.assert_awaited_once_with(
        ids=["p1"],
        embeddings=embeddings,
        documents=["Gold ring"],
        metadatas=[{"category": "Rings"}],
    )


@pytest.mark.asyncio
async def test_upsert(chroma, mock_client, mock_collection):
    chroma._client = mock_client

    await chroma._upsert("products", ["p1"], [[0.1]], ["Gold ring"])

    mock_collection.upsert.assert_awaited_once_with(
        ids=["p1"],
        embeddings=[[0.1]],
        documents=["Gold ring"],
        metadatas=None,
    )


@pytest.mark.asyncio
async def test_update(chroma, mock_client, mock_collection):
    chroma._client = mock_client

    await chroma._update("products", ["p1"], [[0.2]], ["Updated ring"])

    mock_collection.update.assert_awaited_once_with(
        ids=["p1"],
        embeddings=[[0.2]],
        documents=["Updated ring"],
        metadatas=None,
    )


@pytest.mark.asyncio
async def test_get(chroma, mock_client, mock_collection):
    chroma._client = mock_client
    expected = {"ids": ["p1"], "documents": ["Gold ring"], "metadatas": [{}]}
    mock_collection.get.return_value = expected

    result = await chroma._get(
        "products", ids=["p1"], where={"category": "Rings"}, limit=10, offset=2
    )

    assert result == expected
    mock_collection.get.assert_awaited_once_with(
        ids=["p1"],
        where={"category": "Rings"},
        limit=10,
        offset=2,
        include=["documents", "metadatas"],
    )


@pytest.mark.asyncio
async def test_delete(chroma, mock_client, mock_collection):
    chroma._client = mock_client

    await chroma._delete("products", ids=["p1"])

    mock_collection.delete.assert_awaited_once_with(ids=["p1"], where=None)


@pytest.mark.asyncio
async def test_count(chroma, mock_client, mock_collection):
    chroma._client = mock_client

    assert await chroma._count("products") == 3
    mock_collection.count.assert_awaited_once()


@pytest.mark.asyncio
async def test_query(chroma, mock_client, mock_collection):
    chroma._client = mock_client
    expected = {"ids": [["p1"]]}
    mock_collection.query.return_value = expected

    result = await chroma._query(
        "products", [[0.1, 0.2]], n_results=5, where={"category": "Rings"}
    )

    assert result == expected
    mock_collection.query.assert_awaited_once_with(
        query_embeddings=[[0.1, 0.2]],
        n_results=5,
        where={"category": "Rings"},
    )


@pytest.mark.asyncio
async def test_concurrent_get_client_initializes_once(chroma, mock_client):
    with patch(
        "app.db.chroma.base.chromadb.AsyncHttpClient",
        new_callable=AsyncMock,
    ) as factory:
        factory.return_value = mock_client

        clients = await asyncio.gather(
            *(chroma.get_client() for _ in range(10))
        )

        assert all(client is mock_client for client in clients)
        factory.assert_awaited_once()
