"""Does a visual match look like the query: same kind of piece, metal, stones and look?

Leave-one-out over the catalog: each product is a query and its 10 nearest neighbours are
scored against the query's text-derived attributes. Three setups:

- raw:      the original photo, as before background removal
- cutout:   the piece cut out onto white (image_preprocessing.cut_out)
- reranked: cutout, then re-ranked by attributes (visual_rerank), with the query's colours
            read from its own pixels and its look from zero-shot, as for an upload

"Same shoot" measures background leakage: how often a neighbour was photographed the same
way (studio vs lifestyle) as the query, against the chance rate.

Run in the api container (evaluations/ is not mounted; pipe it in):
    docker exec -i -w /app tara-jewellery-api python - --products data/enriched/all_jewellery_products_enriched.json \
        < evaluations/visual-similarity/eval_visual_similarity.py

For a quick sample run (all three phases in ~25 min):
    docker exec -i -w /app tara-jewellery-api python - --products data/enriched/all_jewellery_products_enriched.json --sample 500 \
        < evaluations/visual-similarity/eval_visual_similarity.py
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path.cwd()))

from app.agents.embedding import ImageEmbeddingAgent  # noqa: E402
from app.agents.embedding.image_preprocessing import cached_cut_out, plain_background_mask  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.services.attribute_extraction import (  # noqa: E402
    LOOK_PROMPTS,
    colours_from_cutout,
    from_text,
    look_from_image,
)
from app.services.visual_rerank import query_attributes, rerank  # noqa: E402

K = 10
CANDIDATES = 60


def labels(product: Product) -> dict:
    text = from_text(product)
    stones = set(text["stone_colours"]) - {"white"}
    return {
        "category": product.category.lower(),
        "metal": text["metal_colours"][0] if len(text["metal_colours"]) == 1 else None,
        "look": text["look"],
        "stones": "coloured" if stones else ("plain" if not product.gemstones else None),
    }


async def embed(agent: ImageEmbeddingAgent, images: list) -> np.ndarray:
    vectors = []
    for start in range(0, len(images), 64):
        vectors.extend(await agent.create_embeddings_from_images([load() for load in images[start : start + 64]]))
        print(f"  embedded {min(start + 64, len(images))}/{len(images)}", end="\r", file=sys.stderr)
    return np.asarray(vectors, dtype=np.float32)


def precision(neighbours: list[list[int]], queries: list[dict], field: str) -> float:
    hits = [
        np.mean([queries[j][field] == queries[i][field] for j in row])
        for i, row in enumerate(neighbours)
        if queries[i][field] is not None
    ]
    return float(np.mean(hits))


def report(name: str, neighbours: list[list[int]], queries: list[dict], studio: np.ndarray) -> None:
    same_shoot = np.mean([np.mean(studio[row] == studio[i]) for i, row in enumerate(neighbours)])
    chance = studio.mean() ** 2 + (1 - studio.mean()) ** 2
    print(
        f"{name:<9} category {precision(neighbours, queries, 'category'):.3f}  "
        f"metal {precision(neighbours, queries, 'metal'):.3f}  look {precision(neighbours, queries, 'look'):.3f}  "
        f"stones {precision(neighbours, queries, 'stones'):.3f}  same shoot {same_shoot:.3f} (chance {chance:.3f})"
    )


def nearest(matrix: np.ndarray, k: int) -> list[list[int]]:
    similarity = matrix @ matrix.T
    np.fill_diagonal(similarity, -1)
    return np.argsort(-similarity, axis=1)[:, :k].tolist()


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--products", type=Path, required=True)
    parser.add_argument("--sample", type=int, default=0, help="random sample size (0 = all)")
    args = parser.parse_args()

    root, cache = Path(settings.image_root), Path(settings.image_cutout_cache)
    products, paths = [], []
    for item in json.loads(args.products.read_text(encoding="utf-8")):
        product = Product.model_validate(item)
        path = root / product.category.lower() / f"{product.product_id}.jpg"
        if path.exists():
            products.append(product)
            paths.append(path)

    if args.sample and args.sample < len(products):
        rng = np.random.default_rng(42)
        idx = rng.choice(len(products), args.sample, replace=False)
        products = [products[i] for i in idx]
        paths = [paths[i] for i in idx]

    queries = [labels(product) for product in products]

    agent = ImageEmbeddingAgent()
    raw_images = [lambda p=p: agent.load_image(p) for p in paths]
    studio = []
    for load in raw_images:
        image = load()
        image.thumbnail((256, 256))
        studio.append(plain_background_mask(image) is not None)
    studio = np.asarray(studio)
    print(f"{len(products)} products, {studio.mean():.0%} studio shots\n")

    print("embedding raw photos", file=sys.stderr)
    raw = await embed(agent, raw_images)
    report("raw", nearest(raw, K), queries, studio)

    print("embedding cutouts", file=sys.stderr)
    cut = await embed(agent, [lambda p=p: cached_cut_out(p, cache).image for p in paths])
    report("cutout", nearest(cut, K), queries, studio)

    looks = await agent.zero_shot(cut, list(LOOK_PROMPTS.values()))
    pools = nearest(cut, CANDIDATES)
    similarity = cut @ cut.T
    reranked = []
    for i, pool in enumerate(pools):
        colours = colours_from_cutout(cached_cut_out(paths[i], cache)) or {}
        query = query_attributes(colours.get("metal_colours", []), colours.get("stone_colours", []), look_from_image(looks[i]))
        order = rerank([(products[j], float(similarity[i, j])) for j in pool], query)
        index = {product.product_id: j for j, product in zip(pool, (products[j] for j in pool))}
        reranked.append([index[product.product_id] for product, _ in order[:K]])
    report("reranked", reranked, queries, studio)


if __name__ == "__main__":
    asyncio.run(main())
