"""Simple tests for the MongoDB base helpers using an in-memory fake."""

import pytest

from app.db.mongo.base import MongoCollectionBase


class FakeResult:
    inserted_id = "inserted-id"
    upserted_id = "upserted-id"
    modified_count = 1
    matched_count = 1
    deleted_count = 1


class FakeCursor:
    def __init__(self, documents):
        self.documents = documents
        self.max_items = None

    def limit(self, value):
        self.max_items = value
        return self

    def __aiter__(self):
        async def iterate():
            for document in self.documents[: self.max_items]:
                yield document
        return iterate()


class FakeCollection:
    def __init__(self):
        self.documents = [{"id": "one"}, {"id": "two"}]
        self.calls = []

    async def insert_one(self, document):
        self.calls.append(("insert_one", document))
        return FakeResult()

    async def update_one(self, query, update, upsert=False):
        self.calls.append(("update_one", query, update, upsert))
        return FakeResult()

    async def find_one(self, query):
        self.calls.append(("find_one", query))
        return self.documents[0]

    def find(self, query):
        self.calls.append(("find", query))
        return FakeCursor(self.documents)

    async def delete_one(self, query):
        self.calls.append(("delete_one", query))
        return FakeResult()


class FakeDatabase:
    def __init__(self):
        self.collection = FakeCollection()
        self.commands = []

    def __getitem__(self, name):
        return self.collection

    async def command(self, command):
        self.commands.append(command)
        return {"ok": 1}


@pytest.mark.asyncio
async def test_base_helpers(monkeypatch):
    collection = MongoCollectionBase()
    database = FakeDatabase()
    monkeypatch.setattr(type(collection), "database", property(lambda self: database))

    assert await collection.ping() is True
    assert database.commands == ["ping"]
    assert await collection._insert_one("products", {"id": "one"}) == "inserted-id"
    assert await collection._upsert_one("products", {"id": "one"}, {"name": "ring"})
    assert await collection._update_one("products", {"id": "one"}, {"name": "ring"})
    assert await collection._find_one("products", {"id": "one"}) == {"id": "one"}
    assert await collection._find_many("products", limit=1) == [{"id": "one"}]
    assert await collection._delete_one("products", {"id": "one"}) is True


def test_database_requires_uri(monkeypatch):
    collection = MongoCollectionBase()
    monkeypatch.setattr("app.db.mongo.base.settings.mongodb_uri", None)

    with pytest.raises(RuntimeError, match="MONGODB_URI"):
        _ = collection.database
