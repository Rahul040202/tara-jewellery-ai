"""How far can the image be trusted for attributes the text does not give?

Products whose text names an attribute are the ground truth:
- metal and stone colour from pixels (backend/app/services/attribute_extraction.py)
- look from zero-shot probabilities on the stored image embeddings, over a threshold sweep

Needs ChromaDB, so run it in the api container (evaluations/ is not mounted; pipe it in):
    docker exec -i -w /app tara-jewellery-api python - --products data/all_jewellery_products_clean.json \
        < evaluations/attribute-extraction/eval_attributes.py
"""

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path.cwd()))

from app.agents.embedding.image_preprocessing import cached_cut_out, plain_background_mask  # noqa: E402
from app.db.chroma.collections import ProductImagesCollection  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.services.attribute_extraction import LOOK_PROMPTS, colours_from_cutout, from_text  # noqa: E402

THRESHOLDS = (0.5, 0.6, 0.7, 0.8, 0.9)


def precision_table(pairs: list[tuple[set[str], str]]) -> str:
    """Per predicted label: correct / predicted."""
    predicted, correct = Counter(), Counter()
    for truth, guess in pairs:
        predicted[guess] += 1
        correct[guess] += guess in truth
    return "  ".join(f"{label} {correct[label] / predicted[label]:.2f} ({predicted[label]})" for label in sorted(predicted))


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--products", type=Path, required=True)
    args = parser.parse_args()

    products = [Product.model_validate(item) for item in json.loads(args.products.read_text(encoding="utf-8"))]
    images = ProductImagesCollection()

    # Pixel colours of the cut-out piece, studio and lifestyle shots apart
    pairs = {shoot: {"metal": [], "stone": []} for shoot in ("studio", "lifestyle")}
    plain_with_colour, plain = 0, 0
    for product in products:
        text = from_text(product)
        path = images.image_path(product)
        try:
            original = images.embedding_agent.load_image(path)
            found = colours_from_cutout(cached_cut_out(path, images.cutout_cache))
        except ValueError:
            continue
        if found is None:
            continue
        original.thumbnail((256, 256))
        shoot = "studio" if plain_background_mask(original) is not None else "lifestyle"
        if len(text["metal_colours"]) == 1 and found["metal_colours"]:
            pairs[shoot]["metal"].append((set(text["metal_colours"]), found["metal_colours"][0]))
        # Rubies photograph pink, so a red guess counts for pink stones too
        truth = set(text["stone_colours"]) - {"white"}
        truth |= {"red"} if "pink" in truth else set()
        if "Stone" in product.gemstones and truth and found["stone_colours"]:
            pairs[shoot]["stone"].append((truth, found["stone_colours"][0]))
        if not product.gemstones:
            plain += 1
            plain_with_colour += bool(found["stone_colours"])

    for shoot, found in pairs.items():
        print(f"{shoot}: metal colour, {len(found['metal'])} labelled: {precision_table(found['metal'])}")
        print(f"{shoot}: stone colour, {len(found['stone'])} labelled: {precision_table(found['stone'])}")
    print(f"stone colour found on plain pieces: {plain_with_colour}/{plain} (some are untagged stones)")

    # Look, zero-shot
    try:
        ids, matrix, _ = await images.get_embeddings()
    finally:
        await images.close()
    probabilities = await images.embedding_agent.zero_shot(matrix, list(LOOK_PROMPTS.values()))
    by_id = {product.product_id: product for product in products}
    labelled = [(from_text(by_id[pid])["look"], p) for pid, p in zip(ids, probabilities) if pid in by_id]
    labelled = [(truth, p) for truth, p in labelled if truth]
    names = list(LOOK_PROMPTS)
    print(f"\nlook (zero-shot), {len(labelled)} labelled")
    print("threshold  kept    precision per label")
    for threshold in THRESHOLDS:
        kept = [({truth}, names[int(p.argmax())]) for truth, p in labelled if p.max() >= threshold]
        print(f"{threshold:<9}  {len(kept) / len(labelled):6.1%}  {precision_table(kept)}")


if __name__ == "__main__":
    asyncio.run(main())
