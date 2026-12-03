# Image similarity search: evaluation

Production model: **Marqo-FashionSigLIP** (`hf-hub:Marqo/marqo-fashionSigLIP`, open_clip, 768-dim, L2-normalised; cosine similarity). It replaced CLIP ViT-B/32 after the encoder comparison below.
Catalog: 3,494 products with images (2 earrings have no image file).

Reproduce:
- Encoder comparison: `evaluations/image-embedding-model/image_embedding_model_eval.ipynb` → `results/model_summary.csv`, `per_query_metrics.csv` and the charts.
- Deep dive on one model (cutoffs, jewellery check, per category): `venv/bin/python evaluations/image-embedding-model/eval_image_similarity.py --model <model> --ood-dir <non-jewellery images>` → `results/<model>/`.

The seed is 42 everywhere.

## How it is measured

The catalog has no human "these look alike" labels, so three proxies are used.

1. **Customer-photo retrieval.** We sample 300 products (50 per category) and distort each catalog image in six ways: crop/zoom, rotation, colour/lighting, blur+JPEG, a new background, and `phone_photo`, which combines all of them. We then check whether the original product comes back, reporting Recall@k and MRR.
2. **Visual relevance (leave-one-out).** A catalog image is the query, with itself excluded. We score the top 10 by shared category, gemstone presence and metal colour, as nDCG@10 and Precision@k, and compare against a random baseline.
3. **Rejecting non-jewellery uploads.** A zero-shot "is this jewellery?" check and a similarity cutoff are tested on 60–100 non-jewellery photos.

## Choosing the encoder

Seven encoders ran on the same 1,800 customer-photo queries against the full catalog (notebook, sections 8–11).

| Model | Photo R@10 | Phone photo R@10 | nDCG@10 | Category P@10 | Non-jewellery rejected | Category detection (phone) | CPU ms/upload |
|---|---|---|---|---|---|---|---|
| DINOv2-base | **0.992** | **0.970** | 0.707 | 0.896 | n/a (no text side) | n/a | 441 |
| DINOv2-small | 0.990 | 0.953 | 0.686 | 0.884 | n/a | n/a | **40** |
| **Marqo-FashionSigLIP** | 0.986 | 0.937 | **0.773** | **0.904** | 0.99 | **0.94** | 99 |
| SigLIP2-base | 0.967 | 0.870 | 0.764 | 0.896 | 1.00 | 0.94 | 143 |
| CLIP ViT-L/14 | 0.961 | 0.810 | 0.728 | 0.845 | 0.96 | 0.81 | 434 |
| CLIP ViT-B/16 | 0.933 | 0.737 | 0.729 | 0.860 | 0.99 | 0.77 | 159 |
| CLIP ViT-B/32 (previous) | 0.907 | 0.657 | 0.707 | 0.845 | 0.97 | 0.78 | 85 |

**Rule.** The winner is the highest Photo R@10 within the 500 ms CPU budget. Models within 0.01 of the best are separated by nDCG@10. A switch needs at least +0.02 Photo R@10 with no more than 0.01 lost in nDCG@10.

**Decision.** Three models came within 0.01 of the best Photo R@10: Marqo, DINOv2-base and DINOv2-small. Of these, **Marqo-FashionSigLIP** has the best nDCG@10. Compared with CLIP ViT-B/32 it gains +0.079 Photo R@10 and +0.066 nDCG@10, so it passed the rule.

- DINOv2 is slightly better at finding the *exact* product. Its results are less visually related, though, and it has no text side, so it would need a second model for the jewellery check.
- Latency was measured on an M1 while some runs overlapped, so treat the timings as indicative.

## Marqo-FashionSigLIP in detail

### Customer-photo retrieval (n=300 per row)

| Query distortion | R@1 | R@5 | R@10 | MRR | Top-5 same category |
|---|---|---|---|---|---|
| Blur + JPEG | 1.00 | 1.00 | 1.00 | 1.00 | 0.93 |
| Rotate ±30° | 0.97 | 1.00 | 1.00 | 0.98 | 0.93 |
| Colour / lighting | 0.97 | 0.99 | 0.99 | 0.98 | 0.93 |
| Crop / zoom | 0.96 | 0.98 | 0.98 | 0.97 | 0.91 |
| New background | 0.89 | 0.97 | 0.98 | 0.92 | 0.92 |
| **Phone photo (all combined)** | **0.73** | **0.88** | **0.93** | **0.80** | **0.90** |

Phone photo by category (R@1 / R@10):

| Category | Marqo | CLIP ViT-B/32 |
|---|---|---|
| Necklaces | 0.92 / 0.98 | 0.60 / 0.84 |
| Bracelets | 0.86 / 0.96 | 0.40 / 0.74 |
| Bangles | 0.82 / 0.96 | 0.44 / 0.64 |
| Earrings | 0.66 / 0.94 | 0.06 / 0.30 |
| Pendants | 0.66 / 0.90 | 0.40 / 0.72 |
| Rings | 0.48 / 0.84 | 0.28 / 0.60 |

### Visual relevance (leave-one-out, n=3,494)

| Attribute | P@5 | P@10 | Random | CLIP ViT-B/32 P@5 |
|---|---|---|---|---|
| Category | **0.97** | 0.96 | 0.27 | 0.94 |
| Has gemstones vs plain | **0.93** | 0.92 | 0.51 | 0.88 |
| Metal colour (yellow/rose/white) | 0.79 | 0.78 | 0.66 | 0.79 |

### Rejecting non-jewellery uploads

| Method | Phone photos kept | Non-jewellery rejected |
|---|---|---|
| Zero-shot check, P(jewellery) ≥ 0.5 | 100% | 96.7% |
| Similarity floor 0.65 | 99.7% | 95% |
| Both (as in the API) | 99.7% | ≥ 96.7% (at least the better of the two) |

With CLIP, non-jewellery images reached a similarity of 0.89 against the catalog, so no cutoff could separate them. With Marqo, the best non-jewellery match is **0.67**, while 98% of phone photos score **≥ 0.745**.

The API uses a floor of **0.65** (`image_min_similarity`). It is lower than the sweep's suggested 0.74 because the floor applies to every result, not just the top one. A higher floor would thin out the lower-ranked cards.

### Detected category (the suggested "Show only" chip)

| Query | Marqo | CLIP ViT-B/32 |
|---|---|---|
| Catalog images | 0.97 | 0.86 |
| New background | 0.96 | 0.85 |
| Phone photo | 0.92 | 0.75 |

## What this means

- **Casual photos now work.** The exact product is in the top 10 for 93% of phone photos, up from 64%. 90% of the top 5 are the right type of piece.
- **The ring/bangle and earring weaknesses mostly went away.** Earrings phone-photo R@10 rose from 0.30 to 0.94. Rings remain the hardest category (R@1 0.48), because a ring photo has nothing that shows its scale.
- **Metal colour is still weak.** It is only 13 points above random for both models. Customers who care about metal should combine image search with the metal filter.
- **Catalog duplicates.** 103 products share a near-identical image with another product (similarity ≥ 0.97), such as colour variants.

## Ways to improve, if needed

1. Done: the "Show only" category chips, with the detected category suggested first.
2. Done: switched to Marqo-FashionSigLIP (see "Choosing the encoder").
3. Crop the uploaded photo to the jewellery itself (for example with an object detector) before embedding. This targets the remaining background and ring weakness.
4. Re-rank the top 50 by metal colour, using the zero-shot prompts "yellow/rose/white gold".
5. Label 100–200 real customer photos so the evaluation no longer relies only on simulated ones.
