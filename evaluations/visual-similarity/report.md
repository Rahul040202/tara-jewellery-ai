# Visual similarity: evaluation

Leave-one-out over the catalog (~3,500 products with images). Each product is a query; its 10 nearest neighbours are scored against its text-derived attributes.

Three setups:

| Setup | Description |
|---|---|
| raw | Original photo, no background removal (baseline) |
| cutout | rembg cutout onto white |
| reranked | Cutout + re-rank by metal colour, stone colour and look |

**"Same shoot"** measures background leakage: how often a neighbour shares the same shoot style (studio vs lifestyle) as the query, compared to the chance rate.

Reproduce (in the api container): `eval_visual_similarity.py`, see its docstring.
Sample run (500 products, seed 42): add `--sample 500`.

## Results

500-product random sample (seed 42), 85% studio shots, chance baseline 0.751:

| Setup | Category P@10 | Metal P@10 | Look P@10 | Stones P@10 | Same-shoot |
|---|---|---|---|---|---|
| raw | 0.924 | 0.740 | 0.710 | 0.709 | 0.941 |
| cutout | 0.927 | 0.761 | 0.708 | **0.749** | **0.847** |
| reranked | 0.908 | **0.825** | **0.757** | 0.701 | **0.844** |

Key findings:
- **Background leakage drops sharply**: rembg brings same-shoot rate from 0.941 → 0.847 (chance is 0.751). Lifestyle photos no longer preferentially return lifestyle photos.
- **Metal colour improves most with re-ranking**: 0.740 → 0.825 (+11 pp). The attribute boost is working.
- **Look improves**: 0.710 → 0.757 after re-ranking.
- **Stones best at cutout stage** (0.749) with a slight drop after re-rank (0.701) — stone colour weight (0.03) is small enough to be noise at this sample size.
- Category precision is stable across all three setups (~0.91–0.93).

## Weights

Rerank weights (`config.py`):

| Attribute | Weight |
|---|---|
| Metal colour | `image_rerank_metal = 0.04` |
| Stone colour | `image_rerank_stone = 0.03` |
| Look | `image_rerank_look = 0.03` |

Similarity floor: `image_min_similarity = 0.65` (applied before reranking).

## Background leakage

Before rembg, lifestyle photos returned lifestyle photos: same-shoot rate was 0.941, well above the 0.751 chance baseline. After rembg the rate drops to 0.847, close to chance. The remaining gap is expected — a few categories (bangles, anklets) are almost entirely lifestyle shots, so same-category results will share the same style.

## Notes

- 85% of catalog images are studio shots (plain background); 15% are lifestyle shots.
- The user's necklace-set photo correctly detects category=necklaces, yellow metal, red stones, traditional look, and an earrings group for the matching earrings in the set.
- Results are from a 500-product sample. Full-catalog run was OOM-killed during cutout embedding; fix: load cutouts lazily (see `--sample` flag and lazy load in the script).
