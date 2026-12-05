"""Metal colour, stones and look of a product: from its text first, its image for the gaps."""

import re

import numpy as np
from PIL import Image

from app.agents.embedding.image_preprocessing import Cutout
from app.constants.catalog import STONE_PATTERNS
from app.domain.product import Product

_TONE = r"(?:yellow|rose|pink|white)"
_METAL = re.compile(rf"\b((?:{_TONE}[\s,/&-]*(?:and\s+)?)+)gold\b")
_TONES = re.compile(_TONE)

_STONES = [(re.compile(rf"\b(?:{pattern})\b"), stone) for pattern, stone in STONE_PATTERNS.items()]
# These come in many colours, so a colour named in the text wins over the usual one
VARIABLE_COLOUR = {"tourmaline", "topaz", "garnet", "opal", "spinel", "sapphire", "enamel"}

_COLOUR_WORDS = {
    "white": "white", "red": "red", "pink": "pink", "green": "green", "blue": "blue",
    "purple": "purple", "violet": "purple", "black": "black", "yellow": "yellow",
    "multi-coloured": "multi", "multicoloured": "multi", "multi-colored": "multi", "colourful": "multi",
}
_STONE_NOUN = r"(?:stones?|gemstones?|zirconias?|enamel|beads|crystals?|tourmalines?|sapphires?|topaz|onyx|pearls?|cz)"
_STONE_COLOUR = re.compile(
    rf"\b({'|'.join(map(re.escape, _COLOUR_WORDS))})\s+(?:(?!gold\b)[a-z-]+\s+){{0,2}}?{_STONE_NOUN}\b"
)

_TRADITIONAL = re.compile(
    r"\b(?:temple|antique|kundan|polki|uncut|nakshi|nava?ratna|meenakari|jhumkas?|jhumkis?|filigree|"
    r"ethnic|traditional|bridal|festive|lakshmi|laxmi|peacock|paisley|kasu|coin)\b"
)
_MODERN = re.compile(r"\b(?:modern|contemporary|minimal(?:ist)?|sleek|geometric|everyday|workwear|office)\b")

# Look from the image: zero-shot prompts and the lowest probability trusted per label
LOOK_PROMPTS = {
    "traditional": "traditional Indian gold jewellery with temple or antique design",
    "modern": "modern minimalist jewellery",
}
LOOK_THRESHOLDS = {"traditional": 0.8, "modern": 0.9}

# Colours from pixels, tuned in evaluations/attribute-extraction (hue in degrees)
ROSE_MAX_HUE = 24
GOLD_HUES = (15, 62)
STONE_HUES = {"red": ((315, 360), (0, 15)), "purple": ((255, 315),), "blue": ((185, 255),)}
MIN_STONE_SHARE = 0.015


def _text(product: Product) -> str:
    return f"{product.name or ''} {product.description or ''}".casefold()


def metal_colours_from_text(text: str) -> list[str]:
    found = set()
    for phrase in _METAL.findall(text):
        found.update("rose" if tone == "pink" else tone for tone in _TONES.findall(phrase))
    return sorted(found)


def stones_from_text(text: str, gemstones: list[str]) -> tuple[list[str], list[str]]:
    """Stone types and stone colours named in the text."""
    types = {stone for pattern, (stone, _) in _STONES if pattern.search(text)}
    if "Diamond" in gemstones:
        types.add("diamond")
    named = {_COLOUR_WORDS[word] for word in _STONE_COLOUR.findall(text)}

    colours = set(named)
    for pattern, (stone, colour) in _STONES:
        if stone in types and colour and not (named and stone in VARIABLE_COLOUR):
            colours.add(colour)
    return sorted(types), sorted(colours)


def look_from_text(product: Product, text: str) -> str | None:
    occasions = " ".join(product.occasion).casefold()
    traditional = len(_TRADITIONAL.findall(text)) + len(_TRADITIONAL.findall(occasions))
    modern = len(_MODERN.findall(text)) + len(_MODERN.findall(occasions))
    if product.metal_purity == "22K":
        traditional += 1
    elif product.metal_purity in {"9K", "14K"}:
        modern += 1
    if traditional == modern:
        return None
    return "traditional" if traditional > modern else "modern"


def from_text(product: Product) -> dict:
    text = _text(product)
    stone_types, stone_colours = stones_from_text(text, product.gemstones)
    return {
        "metal_colours": metal_colours_from_text(text),
        "stone_types": stone_types,
        "stone_colours": stone_colours,
        "look": look_from_text(product, text),
    }


def colours_from_pixels(image: Image.Image, mask: np.ndarray) -> dict:
    """Metal colour from the gold pixels' hue, stone colour from the largest saturated non-gold area."""
    hsv = np.asarray(image.convert("HSV"), dtype=np.float32) / 255
    hue, sat, val = hsv[..., 0] * 360, hsv[..., 1], hsv[..., 2]
    found = {"metal_colours": [], "stone_colours": []}

    gold = mask & (sat > 0.18) & (val > 0.35) & (hue >= 5) & (hue <= 60)
    if gold.sum() >= 50:
        found["metal_colours"] = ["rose" if np.median(hue[gold]) < ROSE_MAX_HUE else "yellow"]

    vivid = mask & (sat > 0.45) & (val > 0.2) & ~((hue >= GOLD_HUES[0]) & (hue <= GOLD_HUES[1]))
    shares = {
        colour: sum((vivid & (hue >= low) & (hue < high)).sum() for low, high in ranges) / max(mask.sum(), 1)
        for colour, ranges in STONE_HUES.items()
    }
    colour, share = max(shares.items(), key=lambda item: item[1])
    if share >= MIN_STONE_SHARE:
        found["stone_colours"] = [colour]
    return found


def colours_from_cutout(cutout: Cutout, size: int = 256) -> dict | None:
    """Pixel colours of an isolated piece; None when nothing was isolated."""
    if cutout.mask is None:
        return None
    image = cutout.image.resize((size, size))
    mask = np.asarray(Image.fromarray(cutout.mask.astype(np.uint8) * 255).resize((size, size))) > 127
    return colours_from_pixels(image, mask)


def look_from_image(probabilities: np.ndarray) -> str | None:
    index = int(probabilities.argmax())
    label = list(LOOK_PROMPTS)[index]
    return label if probabilities[index] >= LOOK_THRESHOLDS[label] else None


def fill_from_image(
    product: Product, found: dict, pixel_colours: dict | None, look_probabilities: np.ndarray | None
) -> dict[str, str]:
    """Fill fields the text left empty; returns field -> source for every field set."""
    sources = {field: "text" for field, value in found.items() if value}
    from_image = dict(pixel_colours or {})
    # Stone colour only for pieces listed with coloured stones
    if "Stone" not in product.gemstones:
        from_image.pop("stone_colours", None)
    if look_probabilities is not None:
        from_image["look"] = look_from_image(look_probabilities)
    for field, value in from_image.items():
        if value and not found.get(field):
            found[field] = value
            sources[field] = "image"
    return sources
