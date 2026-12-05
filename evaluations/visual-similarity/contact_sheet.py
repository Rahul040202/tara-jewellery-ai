"""Render photo-search results as one image, to check by eye.

Sends each photo to the running API (POST /api/search/image) and draws the photo, the
detected attributes, the top matches and any extra groups (e.g. earrings in a set).

    venv/bin/python evaluations/visual-similarity/contact_sheet.py evaluations/visual-similarity/photos/*.png \
        --out evaluations/visual-similarity/results
"""

import argparse
import json
import urllib.request
import uuid
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

THUMB = 150
PER_ROW = 6


def search(api: str, path: Path, category: str | None) -> dict:
    boundary = uuid.uuid4().hex
    fields = b""
    if category:
        fields = f'--{boundary}\r\nContent-Disposition: form-data; name="category"\r\n\r\n{category}\r\n'.encode()
    body = (
        fields
        + f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{path.name}"\r\n'
        f"Content-Type: image/{path.suffix.lstrip('.').replace('jpg', 'jpeg')}\r\n\r\n".encode()
        + path.read_bytes()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    request = urllib.request.Request(
        f"{api}/api/search/image", data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
    )
    return json.load(urllib.request.urlopen(request))


def thumb(source) -> Image.Image:
    data = source.read_bytes() if isinstance(source, Path) else urllib.request.urlopen(source).read()
    image = Image.open(BytesIO(data)).convert("RGB")
    image.thumbnail((THUMB, THUMB))
    tile = Image.new("RGB", (THUMB, THUMB), "white")
    tile.paste(image, ((THUMB - image.width) // 2, (THUMB - image.height) // 2))
    return tile


def sheet(path: Path, result: dict, out: Path) -> None:
    rows = [("matches", result.get("products", [])[:PER_ROW])]
    rows += [(group["category"], group["products"][:PER_ROW]) for group in result.get("groups", [])]
    width, row_height = 10 + (PER_ROW + 1) * (THUMB + 10), THUMB + 40
    canvas = Image.new("RGB", (width, 10 + len(rows) * row_height + 20), "#eee")
    draw = ImageDraw.Draw(canvas)
    canvas.paste(thumb(path), (10, 10))
    draw.text((10, THUMB + 14), f"{result.get('applied_category') or result.get('detected_category')}", fill="black")
    draw.text((10, THUMB + 28), json.dumps(result.get("attributes", {}))[:28], fill="black")
    for r, (label, products) in enumerate(rows):
        y = 10 + r * row_height
        draw.text((THUMB + 20, y - 2 if r else y), "" if r == 0 else label, fill="black")
        for c, product in enumerate(products):
            x = 10 + (c + 1) * (THUMB + 10)
            canvas.paste(thumb(product["image_url"]), (x, y + 10 if r else y))
            colours = "/".join(product.get("metal_colours") or [])
            draw.text((x, y + THUMB + 12), f"{product['similarity']:.3f} {colours} {product.get('look') or ''}", fill="black")
            draw.text((x, y + THUMB + 24), product["name"].strip()[:24], fill="black")
    canvas.save(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("photos", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--category", default=None, help='e.g. "all" to switch off the automatic category')
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    for path in args.photos:
        result = search(args.api, path, args.category)
        target = args.out / f"{path.stem}.png"
        sheet(path, result, target)
        print(target, result.get("detected_category"), result.get("attributes"), [g["category"] for g in result.get("groups", [])])


if __name__ == "__main__":
    main()
