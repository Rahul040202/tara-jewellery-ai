"""Add metal colour, stones and look to every product, from its text and its image.

Text rules run first; the image only fills gaps: colours from its pixels, the look from a
zero-shot check on the stored image embedding.
Run in the api container, then import the output:

    python -m app.scripts.enrich_products data/all_jewellery_products_clean.json data/enriched/all_jewellery_products_enriched.json
    python -m app.scripts.import_products data/enriched/all_jewellery_products_enriched.json --db mongo
    python -m app.scripts.import_products data/enriched/all_jewellery_products_enriched.json --db chroma
    python -m app.scripts.import_products data/enriched/all_jewellery_products_enriched.json --db image-metadata
"""

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

import numpy as np

from app.agents.embedding.image_preprocessing import cached_cut_out
from app.db.chroma.collections import ProductImagesCollection
from app.models.product import Product
from app.services.attribute_extraction import LOOK_PROMPTS, colours_from_cutout, fill_from_image, from_text

FIELDS = ("metal_colours", "stone_types", "stone_colours", "look")


async def look_probabilities(images: ProductImagesCollection) -> dict[str, np.ndarray]:
    """product_id -> zero-shot look probabilities, from the stored image embeddings."""
    ids, matrix, _ = await images.get_embeddings()
    if not ids:
        return {}
    probabilities = await images.embedding_agent.zero_shot(matrix, list(LOOK_PROMPTS.values()))
    return dict(zip(ids, probabilities))


def pixel_colours(images: ProductImagesCollection, product: Product) -> dict | None:
    try:
        return colours_from_cutout(cached_cut_out(images.image_path(product), images.cutout_cache))
    except (ValueError, OSError):
        return None


async def enrich(source: Path, output: Path, use_images: bool) -> None:
    records = json.loads(source.read_text(encoding="utf-8"))
    images = ProductImagesCollection()
    looks = {}
    if use_images:
        try:
            looks = await look_probabilities(images)
        finally:
            await images.close()

    coverage = Counter()
    for record in records:
        product = Product.model_validate(record)
        found = from_text(product)
        colours = pixel_colours(images, product) if use_images else None
        sources = fill_from_image(product, found, colours, looks.get(product.product_id))
        record.update(found, attribute_sources=sources)
        coverage.update(f"{field}:{source}" for field, source in sources.items())

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Enriched {len(records)} products -> {output}")
    for field in FIELDS:
        text, image = coverage[f"{field}:text"], coverage[f"{field}:image"]
        print(f"  {field:<13} text {text:>5}  image {image:>4}  missing {len(records) - text - image:>5}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="Clean product JSON")
    parser.add_argument("output", type=Path, help="Where to write the enriched JSON")
    parser.add_argument("--no-images", action="store_true", help="Text rules only")
    args = parser.parse_args()
    asyncio.run(enrich(args.source, args.output, not args.no_images))
