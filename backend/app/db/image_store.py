"""Product images on disk, stored as {root}/{category}/{product_id}.jpg."""

from pathlib import Path

from app.core.config import settings


class ImageStore:
    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root or settings.image_root)

    def path(self, category: str | None, product_id: str) -> Path:
        # Folders are lowercase, like the image URLs; ids must not reach outside the root
        if not product_id or Path(product_id).name != product_id:
            raise ValueError(f"Invalid product id for an image path: {product_id!r}")
        return self.root / (category or "").strip().lower() / f"{product_id}.jpg"

    def save(self, category: str | None, product_id: str, data: bytes) -> Path:
        destination = self.path(category, product_id)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        return destination

    def delete(self, category: str | None, product_id: str) -> None:
        self.path(category, product_id).unlink(missing_ok=True)


image_store = ImageStore()
