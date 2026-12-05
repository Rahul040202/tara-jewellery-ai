"""Application exception types."""

from typing import Any


class InvalidInputError(Exception):
    """Client input the app cannot accept; the API answers 422 with ``detail``."""

    def __init__(self, detail: Any) -> None:
        super().__init__(detail)
        self.detail = detail
