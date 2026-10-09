"""Image URL and metadata helpers."""

from pathlib import PurePosixPath


def image_filename(path: str) -> str:
    return PurePosixPath(path).name
