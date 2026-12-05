import numpy as np
import pytest
from PIL import Image

from app.agents.embedding.image_preprocessing import plain_background_mask
from app.models.product import Product
from app.services.attribute_extraction import (
    colours_from_pixels,
    fill_from_image,
    from_text,
    look_from_image,
    metal_colours_from_text,
    stones_from_text,
)


def product(**values) -> Product:
    return Product(product_id="p1", **values)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("crafted in 18 karat yellow gold", ["yellow"]),
        ("18 karat yellow and white gold", ["white", "yellow"]),
        ("14kt yellow white gold multi charm", ["white", "yellow"]),
        ("in rose-gold with diamonds", ["rose"]),
        ("pink gold studs", ["rose"]),
        ("22 karat gold", []),
    ],
)
def test_metal_colours_from_text(text, expected):
    assert metal_colours_from_text(text) == expected


@pytest.mark.parametrize(
    ("text", "gemstones", "types", "colours"),
    [
        ("with rubies and pearls", [], ["pearl", "ruby"], ["red", "white"]),
        ("yellow gold with pink synthetic stones", ["Stone"], [], ["pink"]),
        ("green tourmaline drops", ["Stone"], ["tourmaline"], ["green"]),
        ("tourmaline drops", ["Stone"], ["tourmaline"], ["pink"]),
        ("plain band", ["Diamond"], ["diamond"], ["white"]),
        ("round white cubic zirconia", ["Stone"], ["cubic zirconia"], ["white"]),
        ("a multi-coloured stone", ["Stone"], [], ["multi"]),
    ],
)
def test_stones_from_text(text, gemstones, types, colours):
    assert stones_from_text(text, gemstones) == (types, colours)


def test_yellow_gold_is_not_a_stone_colour():
    assert stones_from_text("yellow gold with ruby", ["Stone"])[1] == ["red"]


def test_look_from_text():
    assert from_text(product(description="temple jhumka", metal_purity="22K"))["look"] == "traditional"
    assert from_text(product(description="sleek geometric hoops", metal_purity="14K"))["look"] == "modern"
    assert from_text(product(description="a ring"))["look"] is None


def studio_shot(piece_rgb, stone_rgb=None) -> Image.Image:
    image = Image.new("RGB", (100, 100), (250, 250, 250))
    image.paste(piece_rgb, (30, 30, 70, 70))
    if stone_rgb:
        image.paste(stone_rgb, (45, 45, 55, 55))
    return image


def test_plain_background_mask_finds_the_piece():
    mask = plain_background_mask(studio_shot((212, 175, 55)))
    assert mask is not None
    assert mask.sum() == 40 * 40


def test_busy_background_has_no_mask():
    noise = np.random.default_rng(0).integers(0, 255, (100, 100, 3), dtype=np.uint8)
    assert plain_background_mask(Image.fromarray(noise)) is None


@pytest.mark.parametrize(
    ("piece", "stone", "metal", "stones"),
    [
        ((212, 175, 55), None, ["yellow"], []),
        ((200, 130, 110), None, ["rose"], []),
        ((212, 175, 55), (200, 20, 40), ["yellow"], ["red"]),
        ((212, 175, 55), (40, 60, 200), ["yellow"], ["blue"]),
    ],
)
def test_colours_from_pixels(piece, stone, metal, stones):
    image = studio_shot(piece, stone)
    found = colours_from_pixels(image, plain_background_mask(image))
    assert found == {"metal_colours": metal, "stone_colours": stones}


def test_look_from_image_needs_confidence():
    assert look_from_image(np.array([0.95, 0.05])) == "traditional"
    assert look_from_image(np.array([0.7, 0.3])) is None
    assert look_from_image(np.array([0.05, 0.95])) == "modern"


def test_fill_from_image_only_fills_gaps():
    item = product(gemstones=["Stone"])
    found = {"metal_colours": ["rose"], "stone_types": [], "stone_colours": [], "look": None}
    sources = fill_from_image(
        item, found, {"metal_colours": ["yellow"], "stone_colours": ["red"]}, np.array([0.95, 0.05])
    )
    assert found == {"metal_colours": ["rose"], "stone_types": [], "stone_colours": ["red"], "look": "traditional"}
    assert sources == {"metal_colours": "text", "stone_colours": "image", "look": "image"}


def test_fill_from_image_skips_stone_colour_without_stones():
    found = {"metal_colours": [], "stone_types": [], "stone_colours": [], "look": None}
    fill_from_image(product(gemstones=[]), found, {"metal_colours": [], "stone_colours": ["red"]}, None)
    assert found["stone_colours"] == []
