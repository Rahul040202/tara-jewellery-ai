"""Re-rank visual matches so metal colour, stone colour and look agree with the query."""

from app.core.config import settings
from app.models.product import Product

# Rubies photograph pink, so these count as the same colour
_SAME_COLOUR = {"pink": "red"}


def _colours(values: list[str]) -> set[str]:
    return {_SAME_COLOUR.get(value, value) for value in values} - {"white"}


def agreement(query: set[str], candidate: set[str]) -> int:
    """+1 when they share a value, -1 when both are known and differ, 0 when either is unknown."""
    if not query or not candidate:
        return 0
    return 1 if query & candidate else -1


def product_attributes(product: Product) -> dict[str, set[str]]:
    return {
        "metal_colors": set(product.metal_colors),
        "stone_colors": _colours(product.stone_colors),
        "look": {product.look} if product.look else set(),
    }


def query_attributes(metal_colors=(), stone_colors=(), look: str | None = None) -> dict[str, set[str]]:
    return {
        "metal_colors": set(metal_colors),
        "stone_colors": _colours(list(stone_colors)),
        "look": {look} if look else set(),
    }


def score(similarity: float, query: dict[str, set[str]], product: Product) -> float:
    found = product_attributes(product)
    stones = agreement(query["stone_colors"], found["stone_colors"])
    # Coloured stones in the query and none on a plain piece is a clash too
    if query["stone_colors"] and not product.gemstones:
        stones = -1
    return (
        similarity
        + settings.image_rerank_metal * agreement(query["metal_colors"], found["metal_colors"])
        + settings.image_rerank_stone * stones
        + settings.image_rerank_look * agreement(query["look"], found["look"])
    )


def rerank(
    matches: list[tuple[Product, float]], query: dict[str, set[str]]
) -> list[tuple[Product, float]]:
    """(product, similarity) pairs, best first by similarity plus attribute agreement."""
    return sorted(matches, key=lambda item: score(item[1], query, item[0]), reverse=True)
