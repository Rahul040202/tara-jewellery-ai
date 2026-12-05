"""Catalog vocabulary shared by schemas, validation and extraction."""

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
    r"diamonds?|polki|uncut|kundan": ("diamond", "white"),
    r"cubic\s+zirconias?|zircons?|cz": ("cubic zirconia", "white"),
    r"ruby|rubies": ("ruby", "red"),
    r"emeralds?": ("emerald", "green"),
    r"sapphires?": ("sapphire", "blue"),
    r"pearls?": ("pearl", "white"),
    r"amethysts?": ("amethyst", "purple"),
    r"onyx": ("onyx", "black"),
    r"tourmalines?": ("tourmaline", "pink"),
    r"citrines?": ("citrine", "yellow"),
    r"corals?": ("coral", "red"),
    r"turquoises?": ("turquoise", "blue"),
    r"tanzanites?": ("tanzanite", "blue"),
    r"topaz": ("topaz", "blue"),
    r"garnets?": ("garnet", "red"),
    r"opals?": ("opal", "white"),
    r"peridots?": ("peridot", "green"),
    r"spinels?": ("spinel", "red"),
    r"lapis": ("lapis", "blue"),
    r"nava?ratna": ("navratna", "multi"),
    r"enamel": ("enamel", None),
}


def category_list(last: str = "and") -> str:
    """Categories as prose: "rings, earrings, ... and bracelets"."""
    names = [category.lower() for category in CATEGORIES]
    return f"{', '.join(names[:-1])} {last} {names[-1]}"
