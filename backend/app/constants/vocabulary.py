"""Words shoppers use for catalog values, as plain lists.

Each entry matches as a whole word or phrase, ignoring case. A space also matches a hyphen
or no space ("ear ring" finds "earring" and "ear-ring"), and a trailing "s" is allowed except
in GENDER_WORDS, where "brides" in a question must not mean "for women". List irregular
plurals ("rubies", "children") yourself.
"""

import re

CATEGORY_WORDS = {
    "Bangles": ["bangle", "kada"],
    "Bracelets": ["bracelet"],
    "Earrings": ["ear ring", "stud", "jhumka", "jhumki", "hoop", "bali"],
    "Necklaces": ["necklace", "choker", "mangalsutra", "haaram", "haram"],
    "Pendants": ["pendant", "locket"],
    "Rings": ["ring", "band"],
}

# Pieces the catalog does not carry, by the label used in replies
UNAVAILABLE_ITEM_WORDS = {
    "anklets": ["anklet", "payal", "paayal"],
    "nose pins": ["nose pin", "nose ring", "nose stud", "nath"],
    "toe rings": ["toe ring", "bichiya", "metti"],
    "maang tikka": ["maang tikka", "mang tikka", "maang tika", "mang tika", "tikka", "tika"],
    "brooches": ["brooch", "brooches"],
    "cufflinks": ["cuff link"],
    "watches": ["watch", "watches", "watch band", "watch strap"],
    "hair accessories": ["tiara", "hair pin", "hair clip", "hair band", "hair accessory", "hair accessories"],
    "waist chains": ["waist belt", "waist chain", "kamarband", "kamarbandh", "oddiyanam"],
    "armlets": ["armlet", "bajuband", "bajubandh"],
}
UNAVAILABLE_METAL_WORDS = {
    "silver": ["silver", "sterling"],
    "platinum": ["platinum"],
    "other metals": [
        "titanium", "brass", "copper", "stainless steel", "artificial", "imitation",
        "fashion jewellery", "fashion jewelry",
    ],
}

# Exact words: no automatic plural
GENDER_WORDS = {
    "Kids": [
        "kid", "kids", "child", "children", "baby", "babies", "toddler", "toddlers", "boy", "boys",
        "girl", "girls",
    ],
    "Women": [
        "women", "woman", "womens", "ladies", "lady", "female", "feminine", "her", "she", "wife", "girlfriend",
        "mother", "mom", "mum", "sister", "daughter", "bride", "fiancee",
    ],
    "Men": [
        "men", "man", "mens", "gents", "gentlemen", "gentleman", "male", "masculine", "him", "he", "husband",
        "boyfriend", "father", "dad", "brother", "son", "groom", "fiance",
    ],
    "Unisex": ["unisex"],
}

GEMSTONE_WORDS = {
    "Diamond": ["diamond", "solitaire"],
    "Stone": [
        "stone", "gem", "gemstone", "ruby", "rubies", "emerald", "sapphire", "pearl",
        "polki", "kundan", "navratna",
    ],
}
METAL_WORDS = {"Gold": ["gold", "golden"]}

# stone type -> (words, its usual colour)
STONE_TYPE_WORDS = {
    "diamond": (["diamond", "polki", "uncut", "kundan"], "white"),
    "cubic zirconia": (["cubic zirconia", "zircon", "cz"], "white"),
    "ruby": (["ruby", "rubies"], "red"),
    "emerald": (["emerald"], "green"),
    "sapphire": (["sapphire"], "blue"),
    "pearl": (["pearl"], "white"),
    "amethyst": (["amethyst"], "purple"),
    "onyx": (["onyx"], "black"),
    "tourmaline": (["tourmaline"], "pink"),
    "citrine": (["citrine"], "yellow"),
    "coral": (["coral"], "red"),
    "turquoise": (["turquoise"], "blue"),
    "tanzanite": (["tanzanite"], "blue"),
    "topaz": (["topaz"], "blue"),
    "garnet": (["garnet"], "red"),
    "opal": (["opal"], "white"),
    "peridot": (["peridot"], "green"),
    "spinel": (["spinel"], "red"),
    "lapis": (["lapis"], "blue"),
    "navratna": (["navratna", "navaratna"], "multi"),
    "enamel": (["enamel"], None),
}

# Stone colour a shopper asks for -> (words, colours searched); red and pink look alike in photos
STONE_COLOUR_WORDS = {
    "red": (["red", "maroon", "crimson", "ruby red"], ("red", "pink")),
    "pink": (["pink"], ("pink", "red")),
    "green": (["green", "emerald green"], ("green",)),
    "blue": (["blue", "navy", "sapphire blue"], ("blue",)),
    "purple": (["purple", "violet", "lavender"], ("purple",)),
    "black": (["black"], ("black",)),
    "multi": (
        ["multi colour", "multi color", "multi coloured", "multi colored", "colourful", "colorful", "rainbow"],
        ("multi",),
    ),
}

LOOK_WORDS = {
    "traditional": [
        "traditional", "ethnic", "temple", "antique", "kundan", "polki", "jhumka", "jhumki", "nakshi",
        "meenakari", "filigree", "heritage", "south indian", "desi",
    ],
    "modern": [
        "modern", "contemporary", "minimal", "minimalist", "minimalistic", "sleek", "trendy", "western",
        "geometric", "chic", "office", "work wear",
    ],
}

SORT_WORDS = {
    "price_asc": [
        "cheapest", "lowest price", "lowest priced", "least expensive", "most affordable", "low to high",
        "lowest to highest", "low to highest", "lowest to high", "inexpensive", "affordable", "cheap",
        "budget friendly", "economical", "pocket friendly",
    ],
    "price_desc": [
        "most expensive", "costliest", "priciest", "highest price", "highest priced", "high to low",
        "highest to lowest", "high to lowest", "highest to low", "premium", "luxury", "luxurious",
        "high end", "exclusive",
    ],
    "weight_asc": ["lightest", "light weight", "featherweight", "least heavy", "feather light"],
    "weight_desc": ["heaviest", "heavy", "heavyweight", "chunky", "bulky"],
}


def words_pattern(words: list[str], plurals: bool = True) -> str:
    """Regex alternation for the words, longest first so phrases win over their parts."""
    ending = "s?" if plurals else ""
    phrases = {r"[\s-]*".join(re.escape(part) for part in word.split()) + ending for word in words}
    return "|".join(sorted(phrases, key=len, reverse=True))


def patterns(vocabulary: dict[str, list[str]], plurals: bool = True) -> dict[str, str]:
    return {value: words_pattern(words, plurals) for value, words in vocabulary.items()}
