"""Product domain model."""

from typing import Any

from pydantic import BaseModel, ConfigDict


class Product(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    price: float | None = None

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "Product":
        values = dict(document)
        values.setdefault("id", str(values.get("_id", "")))
        return cls.model_validate(values)
