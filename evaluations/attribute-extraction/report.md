# Attribute extraction: evaluation

The catalog only says `metal: Gold` and `gemstones: Diamond | Stone`. `app/scripts/enrich_products.py` adds:

| Field | Values | Source |
|---|---|---|
| `metal_colours` | yellow, rose, white (two-tone pieces get two) | text, then pixels |
| `stone_types` | diamond, ruby, emerald, pearl, … | text only |
| `stone_colours` | white, red, pink, green, blue, purple, black, yellow, multi | text, then pixels |
| `look` | traditional, modern | text, then zero-shot on the image embedding |

`attribute_sources` records which source set each field.

Reproduce (in the api container): `eval_attributes.py`, see its docstring.

## Text rules

Coverage on 3,496 products:

| Field | From text |
|---|---|
| metal colour | 3,419 (97.8%) |
| stone type | 2,058 (all diamond and named stones) |
| stone colour | 2,042 |
| look | 2,917 |

## Image: how far it can be trusted

Ground truth is the products whose text already gives the attribute. Precision is "the image agrees with the text" when the image makes a guess.

**Zero-shot on the whole image was not good enough for colours.** Prompts such as "a photo of rose gold jewellery" gave rose 0.45–0.77 and white 0.28–0.51 precision, and stone colour 0.58–0.76: stones are too small a part of the picture. So colours come from pixels instead.

**Pixel colours from rembg cutouts** — now covers both studio and lifestyle shots:

| Shoot type | Attribute | Precision (guesses) |
|---|---|---|
| Studio | Metal: yellow | 0.96 (2,432) |
| Studio | Metal: rose | 0.90 (278) |
| Studio | Stone: red | 0.91 (104) |
| Studio | Stone: purple | 1.00 (4) |
| Studio | Stone: blue | 0.83 (6) |
| Lifestyle | Metal: yellow | 0.93 (357) — used |
| Lifestyle | Metal: rose | 0.53 (72) — not used (unreliable) |
| Lifestyle | Stone: red | 0.75 (28) — not used |

Metal white is not used from images (diamond-heavy yellow pieces look grey). Rubies photograph magenta, so image "red" also covers pink. Pink comes from text only. Lifestyle rose and lifestyle stone colours are below the precision threshold and are skipped.

**Look, zero-shot** ("traditional Indian gold jewellery…" vs "modern minimalist jewellery"), 1,897 labelled:

| Threshold | Kept | Modern | Traditional |
|---|---|---|---|
| 0.5 | 100% | 0.88 | 0.83 |
| 0.7 | 94.9% | 0.89 | 0.84 |
| 0.8 | 90.4% | **0.91** | **0.89** |
| 0.9 | 83.3% | 0.93 | 0.91 |

Used: threshold ≥ 0.8 for both (`LOOK_THRESHOLDS`).

## Result of the enrichment run

| Field | Text | Image | Missing |
|---|---|---|---|
| metal colour | 3,419 | 38 | 39 |
| stone type | 2,058 | 0 | 1,438 (plain gold) |
| stone colour | 2,042 | 2 | 1,452 (plain gold) |
| look | 2,917 | 448 | 131 |

Stone colour is only filled from the image for pieces listed with `Stone`. 120 of 1,525 pieces listed without stones show a stone colour in the photo — some are untagged stones, so these pieces are left alone.

## Limits

- Pixel colours need a valid cutout. The rembg model skips images where the mask covers < 2% or > 95% of the frame (rembg fallback).
- Lifestyle rose metal and lifestyle stone colours are below 90% precision and are not used.
- The text labels are themselves imperfect; for example "Floral Motif Modern Ruby Studded Gold Necklace" shows green stones.
