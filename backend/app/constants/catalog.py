"""Catalog vocabulary shared by schemas, validation and extraction."""

from app.constants.vocabulary import STONE_TYPE_WORDS, words_pattern

# In the order they are listed to customers
CATEGORIES = ("Rings", "Earrings", "Necklaces", "Pendants", "Bangles", "Bracelets")
TARGET_GENDERS = ("Kids", "Men", "Unisex", "Women")
METALS = ("Gold",)
METAL_PURITIES = ("9K", "14K", "18K", "22K")
GEMSTONES = ("Diamond", "Stone")

# Extracted attributes (app/services/attribute_extraction.py)
METAL_COLOURS = ("yellow", "rose", "white")
STONE_TYPES = (
    "diamond", "cubic zirconia", "ruby", "emerald", "sapphire", "pearl", "amethyst", "onyx",
    "tourmaline", "citrine", "coral", "turquoise", "tanzanite", "topaz", "garnet", "opal",
    "peridot", "spinel", "lapis", "navratna", "enamel",
)
STONE_COLOURS = ("white", "red", "pink", "green", "blue", "purple", "black", "yellow", "multi")
LOOKS = ("traditional", "modern")

# pattern -> (stone type, its usual colour)
STONE_PATTERNS = {
    words_pattern(words): (stone, colour) for stone, (words, colour) in STONE_TYPE_WORDS.items()
}


def category_list(last: str = "and") -> str:
    """Categories as prose: "rings, earrings, ... and bracelets"."""
    names = [category.lower() for category in CATEGORIES]
    return f"{', '.join(names[:-1])} {last} {names[-1]}"
