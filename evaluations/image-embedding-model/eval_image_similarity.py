"""Deep-dive evaluation of one image encoder on the Tara catalog (cutoffs, jewellery check, per category).

Usage (from repo root):
    venv/bin/python evaluations/image-embedding-model/eval_image_similarity.py --model clip-ViT-B-32 --ood-dir <folder of non-jewellery images>

The encoder comparison lives in image_embedding_model_eval.ipynb.
"""

import argparse
import asyncio
import csv
import json
import random
import sys
from collections import Counter
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.agents.embedding import ImageEmbeddingAgent  # noqa: E402

KS = (1, 5, 10)
METAL_COLOURS = {"yellow gold": "yellow", "rose gold": "rose", "white gold": "white", "platinum": "white"}
BACKGROUNDS = ("wood", "skin", "fabric", "marble")
AUGMENTATIONS = ("crop_zoom", "rotate", "colour_jitter", "blur_jpeg", "background", "phone_photo")


def metal_colour(product: dict) -> str | None:
    text = f"{product.get('name') or ''} {product.get('description') or ''}".lower()
    found = {colour for phrase, colour in METAL_COLOURS.items() if phrase in text}
    return found.pop() if len(found) == 1 else None


def load_catalog(products_path: Path, image_root: Path) -> list[dict]:
    products = json.loads(products_path.read_text(encoding="utf-8"))
    catalog = []
    for product in products:
        path = image_root / (product.get("category") or "").lower() / f"{product['product_id']}.jpg"
        if path.exists():
            catalog.append({**product, "path": path})
    return catalog


def make_background(size: tuple[int, int], kind: str, rng: random.Random) -> Image.Image:
    w, h = size
    nprng = np.random.default_rng(rng.randrange(1 << 30))
    base = {
        "wood": (122, 84, 52),
        "skin": (224, 172, 140),
        "fabric": (38, 42, 70),
        "marble": (226, 224, 220),
    }[kind]
    gradient = np.linspace(0.85, 1.1, h)[:, None, None]
    noise = nprng.normal(0, 10 if kind != "wood" else 18, (h, w, 1))
    if kind == "wood":
        noise += 14 * np.sin(np.linspace(0, 40, h))[:, None, None]
    pixels = np.clip(np.array(base)[None, None, :] * gradient + noise, 0, 255)
    return Image.fromarray(pixels.astype(np.uint8))


def replace_background(image: Image.Image, rng: random.Random) -> Image.Image:
    array = np.asarray(image).astype(np.int16)
    mask = (array.min(axis=2) > 232) & (np.ptp(array, axis=2) < 12)
    mask_img = Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))
    background = make_background(image.size, rng.choice(BACKGROUNDS), rng)
    return Image.composite(background, image, mask_img)


def crop_zoom(image: Image.Image, rng: random.Random, low=0.6, high=0.85) -> Image.Image:
    w, h = image.size
    side = rng.uniform(low, high)
    cw, ch = int(w * side), int(h * side)
    x, y = rng.randint(0, w - cw), rng.randint(0, h - ch)
    return image.crop((x, y, x + cw, y + ch)).resize((w, h))


def jitter(image: Image.Image, rng: random.Random) -> Image.Image:
    image = ImageEnhance.Brightness(image).enhance(rng.uniform(0.7, 1.3))
    image = ImageEnhance.Contrast(image).enhance(rng.uniform(0.75, 1.25))
    image = ImageEnhance.Color(image).enhance(rng.uniform(0.7, 1.3))
    tint = np.array([rng.uniform(0.92, 1.08), 1.0, rng.uniform(0.92, 1.08)])
    return Image.fromarray(np.clip(np.asarray(image) * tint, 0, 255).astype(np.uint8))


def blur_jpeg(image: Image.Image, rng: random.Random) -> Image.Image:
    image = image.filter(ImageFilter.GaussianBlur(rng.uniform(0.8, 2.0))).resize((480, 480))
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=rng.randint(25, 50))
    return Image.open(BytesIO(buffer.getvalue())).convert("RGB")


def augment(image: Image.Image, kind: str, rng: random.Random) -> Image.Image:
    if kind == "crop_zoom":
        return crop_zoom(image, rng)
    if kind == "rotate":
        return image.rotate(rng.uniform(-30, 30), fillcolor=(247, 247, 247))
    if kind == "colour_jitter":
        return jitter(image, rng)
    if kind == "blur_jpeg":
        return blur_jpeg(image, rng)
    if kind == "background":
        return replace_background(image, rng)
    # phone_photo: everything a casual customer photo might combine
    image = replace_background(image, rng)
    image = image.rotate(rng.uniform(-20, 20), fillcolor=tuple(np.asarray(image)[2, 2].tolist()))
    image = crop_zoom(image, rng, 0.65, 0.9)
    return blur_jpeg(jitter(image, rng), rng)


def precision_at_k(neighbours: np.ndarray, labels: list, k: int) -> tuple[float, float, int]:
    """Mean precision@k over queries with a known label, plus the random baseline."""
    labels_arr = np.array(labels, dtype=object)
    known = np.array([label is not None for label in labels])
    counts = Counter(label for label in labels if label is not None)
    n = len(labels)
    hits = (labels_arr[neighbours[:, :k]] == labels_arr[:, None])[known].mean()
    baseline = np.mean([(counts[label] - 1) / (n - 1) for label in labels if label is not None])
    return float(hits), float(baseline), int(known.sum())


async def build_agent(model_name: str, device: str) -> ImageEmbeddingAgent:
    agent = ImageEmbeddingAgent(model_name, device=device)
    await agent.load_model()
    return agent


async def embed(agent: ImageEmbeddingAgent, images: list[Image.Image]) -> np.ndarray:
    return np.array(await agent.create_embeddings_from_images(images), dtype=np.float32)


async def embed_paths(agent: ImageEmbeddingAgent, paths: list[Path], batch: int = 64) -> np.ndarray:
    chunks = []
    for start in range(0, len(paths), batch):
        images = [agent.load_image(path) for path in paths[start : start + batch]]
        chunks.append(await embed(agent, images))
        print(f"  embedded {min(start + batch, len(paths))}/{len(paths)}", end="\r")
    print()
    return np.vstack(chunks)


async def main(args: argparse.Namespace) -> None:
    out_dir = args.out or Path(__file__).parent / "results" / args.model.split("/")[-1].lower()
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    catalog = load_catalog(args.products, args.image_root)
    print(f"Catalog products with images: {len(catalog)}")
    agent = await build_agent(args.model, args.device)

    print("Embedding catalog...")
    gallery = await embed_paths(agent, [p["path"] for p in catalog])
    sims = gallery @ gallery.T

    # Near-duplicate images under different product IDs (colour variants, reshoots)
    np.fill_diagonal(sims, -1)
    duplicates = sims >= args.duplicate_threshold
    dup_products = int(duplicates.any(axis=1).sum())

    # Leave-one-out attribute precision
    neighbours = np.argsort(-sims, axis=1)[:, : max(KS)]
    attributes = {
        "category": [p.get("category") for p in catalog],
        "gemstone_presence": ["studded" if p.get("gemstones") else "plain" for p in catalog],
        "metal_colour": [metal_colour(p) for p in catalog],
    }
    summary = []
    for name, labels in attributes.items():
        for k in (5, 10):
            precision, baseline, n = precision_at_k(neighbours, labels, k)
            summary.append({"section": "leave_one_out", "metric": f"{name}_precision@{k}", "value": round(precision, 4), "baseline": round(baseline, 4), "n": n})

    # Robustness: augmented queries must retrieve the original product
    by_category: dict[str, list[int]] = {}
    for index, product in enumerate(catalog):
        by_category.setdefault(product["category"], []).append(index)
    per_cat = max(1, args.sample // len(by_category))
    sample = [i for indices in by_category.values() for i in rng.sample(indices, min(per_cat, len(indices)))]
    print(f"Robustness queries: {len(sample)} products x {len(AUGMENTATIONS)} augmentations")

    rows = []
    query_embeddings = {}
    for kind in AUGMENTATIONS:
        queries = []
        for index in sample:
            image = agent.load_image(catalog[index]["path"])
            queries.append(augment(image, kind, random.Random(f"{args.seed}-{kind}-{index}")))
        q = await embed(agent, queries)
        query_embeddings[kind] = q
        scores = q @ gallery.T
        order = np.argsort(-scores, axis=1)
        for row, index in enumerate(sample):
            rank = int(np.where(order[row] == index)[0][0]) + 1
            top1 = int(order[row, 0])
            rows.append({
                "augmentation": kind,
                "product_id": catalog[index]["product_id"],
                "category": catalog[index]["category"],
                "rank": rank,
                "true_similarity": round(float(scores[row, index]), 4),
                "top1_product_id": catalog[top1]["product_id"],
                "top1_similarity": round(float(scores[row, top1]), 4),
                "top1_is_duplicate": bool(top1 != index and duplicates[index, top1]),
                "top1_same_category": catalog[top1]["category"] == catalog[index]["category"],
                "top5_same_category": float(np.mean([catalog[j]["category"] == catalog[index]["category"] for j in order[row, :5]])),
            })

    def robustness(subset: list[dict], scope: str) -> None:
        ranks = np.array([r["rank"] for r in subset])
        for k in KS:
            summary.append({"section": "robustness", "metric": f"recall@{k}", "scope": scope, "value": round(float((ranks <= k).mean()), 4), "n": len(subset)})
        summary.append({"section": "robustness", "metric": "recall@1_duplicate_aware", "scope": scope, "value": round(float(np.mean([r["rank"] == 1 or r["top1_is_duplicate"] for r in subset])), 4), "n": len(subset)})
        summary.append({"section": "robustness", "metric": "mrr", "scope": scope, "value": round(float((1 / ranks).mean()), 4), "n": len(subset)})
        summary.append({"section": "robustness", "metric": "top5_category_precision", "scope": scope, "value": round(float(np.mean([r["top5_same_category"] for r in subset])), 4), "n": len(subset)})

    for kind in AUGMENTATIONS:
        robustness([r for r in rows if r["augmentation"] == kind], kind)
    for category in sorted(by_category):
        robustness([r for r in rows if r["augmentation"] == "phone_photo" and r["category"] == category], f"phone_photo/{category}")

    # Similarity cutoff: keep jewellery photos, reject non-jewellery images
    thresholds = []
    if args.ood_dir:
        ood_paths = sorted(p for p in args.ood_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
        ood_embeddings = await embed_paths(agent, ood_paths)
        ood_top1 = (ood_embeddings @ gallery.T).max(axis=1)
        phone_top1 = np.array([r["top1_similarity"] for r in rows if r["augmentation"] == "phone_photo"])
        all_top1 = np.array([r["top1_similarity"] for r in rows])
        for t in np.arange(0.50, 0.96, 0.01):
            thresholds.append({
                "threshold": round(float(t), 2),
                "phone_photo_kept": round(float((phone_top1 >= t).mean()), 4),
                "all_augmented_kept": round(float((all_top1 >= t).mean()), 4),
                "non_jewellery_rejected": round(float((ood_top1 < t).mean()), 4),
            })
        good = [row for row in thresholds if row["phone_photo_kept"] >= 0.98]
        chosen = good[-1] if good else thresholds[0]
        summary.append({"section": "cutoff", "metric": "recommended_min_similarity", "value": chosen["threshold"], "n": len(ood_paths)})
        summary.append({"section": "cutoff", "metric": "non_jewellery_rejected_at_cutoff", "value": chosen["non_jewellery_rejected"], "n": len(ood_paths)})
        summary.append({"section": "cutoff", "metric": "phone_photo_kept_at_cutoff", "value": chosen["phone_photo_kept"], "n": len(phone_top1)})
        summary.append({"section": "cutoff", "metric": "non_jewellery_top1_similarity_max", "value": round(float(ood_top1.max()), 4), "n": len(ood_paths)})
        summary.append({"section": "cutoff", "metric": "phone_photo_top1_similarity_p02", "value": round(float(np.percentile(phone_top1, 2)), 4), "n": len(phone_top1)})

        # Zero-shot jewellery check used by the API (P(jewellery) >= 0.5)
        async def accepted(embeddings: np.ndarray) -> float:
            probs = [(await agent.classify(e.tolist()))[0] for e in embeddings]
            return round(float(np.mean(np.array(probs) >= 0.5)), 4)

        summary.append({"section": "jewellery_gate", "metric": "catalog_images_accepted", "value": await accepted(gallery), "n": len(gallery)})
        for kind in AUGMENTATIONS:
            summary.append({"section": "jewellery_gate", "metric": "augmented_accepted", "scope": kind, "value": await accepted(query_embeddings[kind]), "n": len(sample)})
        detected = [(await agent.classify(e.tolist()))[1] for e in gallery]
        summary.append({"section": "category_detection", "metric": "accuracy", "scope": "catalog", "value": round(float(np.mean([d == p["category"].lower() for d, p in zip(detected, catalog)])), 4), "n": len(catalog)})
        for kind in ("background", "phone_photo"):
            detected = [(await agent.classify(e.tolist()))[1] for e in query_embeddings[kind]]
            summary.append({"section": "category_detection", "metric": "accuracy", "scope": kind, "value": round(float(np.mean([d == catalog[i]["category"].lower() for d, i in zip(detected, sample)])), 4), "n": len(sample)})
        summary.append({"section": "jewellery_gate", "metric": "non_jewellery_rejected", "value": round(1 - await accepted(ood_embeddings), 4), "n": len(ood_paths)})

    summary.append({"section": "catalog", "metric": "products_with_near_duplicate_image", "value": dup_products, "n": len(catalog)})

    write_csv(out_dir / "summary.csv", summary)
    write_csv(out_dir / "per_query_metrics.csv", rows)
    if thresholds:
        write_csv(out_dir / "threshold_sweep.csv", thresholds)
    for row in summary:
        scope = f" [{row['scope']}]" if row.get("scope") else ""
        baseline = f"  (random {row['baseline']})" if "baseline" in row else ""
        print(f"{row['section']:>14} {row['metric']}{scope}: {row['value']}{baseline}")


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--products", type=Path, default=ROOT / "Data/dataset-clean/all_jewellery_products_clean.json")
    parser.add_argument("--image-root", type=Path, default=ROOT / "Data/dataset/images")
    parser.add_argument("--ood-dir", type=Path, help="Folder of non-jewellery images for the cutoff analysis")
    parser.add_argument("--model", default="hf-hub:Marqo/marqo-fashionSigLIP", help="Image encoder to evaluate")
    parser.add_argument("--out", type=Path, help="Output folder (default: results/<model>)")
    parser.add_argument("--sample", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--duplicate-threshold", type=float, default=0.97)
    parser.add_argument("--device", default="mps" if sys.platform == "darwin" else "cpu")
    asyncio.run(main(parser.parse_args()))
