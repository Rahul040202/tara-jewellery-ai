"""Patterns for reading catalog filters out of customer text; word lists live in vocabulary.py."""

from app.constants.catalog import METAL_PURITIES
from app.constants.vocabulary import (
    CATEGORY_WORDS,
    GEMSTONE_WORDS,
    GENDER_WORDS,
    LOOK_WORDS,
    METAL_WORDS,
    SORT_WORDS,
    STONE_COLOUR_WORDS,
    UNAVAILABLE_ITEM_WORDS,
    UNAVAILABLE_METAL_WORDS,
    patterns,
    words_pattern,
)

CATEGORY_PATTERNS = patterns(CATEGORY_WORDS)
# A chain is a necklace unless another piece is named ("chain bracelet")
CHAIN = r"chains?"
# Pieces and metals the catalog does not carry: label -> pattern
UNAVAILABLE_ITEMS = patterns(UNAVAILABLE_ITEM_WORDS)
UNAVAILABLE_METALS = patterns(UNAVAILABLE_METAL_WORDS)
# "silver colour" means white gold, which the catalog has
SILVER_LOOK = r"silver[\s-]*(?:colou?r(?:ed)?|tone[d]?|look(?:ing)?|finish)"
GENDER_PATTERNS = patterns(GENDER_WORDS, plurals=False)
# An age under this is a child
KIDS_AGE = 13
AGE = r"(\d{1,2})[\s-]*(yrs?|years?|months?)[\s-]*olds?\b|\baged?\s+(\d{1,2})\b"
GEMSTONE_PATTERNS = patterns(GEMSTONE_WORDS)
METAL_PATTERNS = patterns(METAL_WORDS)
PURITY_UNIT = r"(?:k|kt|karats?|carats?|ct)"
PURITY_PATTERNS = {
    purity: rf"{purity[:-1]}\s*{PURITY_UNIT}" for purity in METAL_PURITIES
}
NEGATION = r"(?:no|without|non|not|avoid|except|minus)[\s-]+(?:\w+\s+)?"
# Plain metal: neither diamonds nor stones
PLAIN_GOLD = r"plain\s+gold|only\s+gold|just\s+gold|all\s+gold|no\s+(?:stones?|gems?|gemstones?)|without\s+(?:any\s+)?(?:stones?|gems?|gemstones?)"

# Gold colours; "yellow and white gold" names two
METAL_TONE = r"(?:yellow|rose|pink|white)"
METAL_COLOURS = rf"\b((?:{METAL_TONE}[\s,/&-]*(?:(?:and|or)\s+)?)+)gold\b"
# Stone colour asked for -> (pattern, colours searched)
STONE_COLOUR_PATTERNS = {
    colour: (words_pattern(words), searched) for colour, (words, searched) in STONE_COLOUR_WORDS.items()
}
# Stone types implied by the Diamond filter instead
STONE_TYPES_AS_GEMSTONE = {"diamond"}

LOOK_PATTERNS = patterns(LOOK_WORDS)
SORT_PATTERNS = patterns(SORT_WORDS)
CLEAR_PATTERNS = {
    "price": r"any\s+(?:budget|price)|no\s+budget(?:\s+limit)?|(?:budget|price|money|cost)\s+(?:is\s+)?(?:no\s+(?:bar|object|issue|problem|constraint)|not\s+an?\s+(?:issue|problem|constraint)|doesn'?t\s+matter)|"
    r"forget\s+(?:the\s+|my\s+)?(?:budget|price)|remove\s+(?:the\s+)?(?:budget|price)(?:\s+filter)?|ignore\s+(?:the\s+)?(?:budget|price)",
    "category": r"any\s+(?:category|type|kind)(?:\s+of\s+jewel(?:le)?ry)?|all\s+(?:categories|types|kinds)|any\s+jewel(?:le)?ry",
    "gender": r"any\s+gender|for\s+anyone|for\s+everyone|men\s+or\s+women|women\s+or\s+men",
    "metal": r"any\s+(?:purity|karat|carat|gold\s+colou?r|colou?r\s+of\s+gold)",
    "stones": r"any\s+stones?|with\s+or\s+without\s+(?:stones?|diamonds?|gems?)",
    "all": r"start\s+(?:over|again|afresh)|reset|clear\s+(?:all\s+)?(?:the\s+|my\s+)?filters|new\s+search|"
    r"from\s+scratch|forget\s+(?:all\s+(?:of\s+)?)?(?:that|it|everything|this)|show\s+(?:me\s+)?everything",
}

# Weights in grams
WEIGHT_UNIT = r"(?:g|gm|gms|grams?|gr)\b"
WEIGHT_NUMBER = r"(\d+(?:\.\d+)?)"
WEIGHT_MAX_CUE = r"under|below|less\s+than|lighter\s+than|within|up\s*to|upto|max(?:imum)?|not\s+more\s+than|<"
WEIGHT_MIN_CUE = r"above|over|more\s+than|heavier\s+than|at\s+least|min(?:imum)?|>"
# Bare amounts ("rings 25k") are a budget ceiling; smaller bare numbers are sizes or ages
MIN_BARE_PRICE = 1000
NOT_A_PRICE_AFTER = r"mm|cm|inch(?:es)?|years?|yrs?|months?|pieces?|pcs|%|days?"

# Words that justify each value; used to drop values the LLM made up.
EVIDENCE_PATTERNS = {
    "category": CATEGORY_PATTERNS,
    "target_gender": GENDER_PATTERNS,
    "metal": METAL_PATTERNS,
    "metal_purity": PURITY_PATTERNS,
    "gemstones": GEMSTONE_PATTERNS,
}
PRICE_EVIDENCE = (
    r"\d|\b(?:lakhs?|lacs?|crores?|thousands?|hundreds?|budget|price|cost|cheap|"
    r"affordable|expensive|rupees?|rs|inr)\b|₹"
)
SOFT_STOPWORDS = {"wear", "wears", "style", "styles", "occasion", "occasions", "look"}
MIN_SOFT_TOKEN_LENGTH = 4
SOFT_STEM_LENGTH = 5

AMOUNT = r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousands?|l|lakhs?|lacs?|cr|crores?)?\b"
MULTIPLIERS = {"k": 1e3, "thousand": 1e3, "l": 1e5, "lakh": 1e5, "lac": 1e5, "cr": 1e7, "crore": 1e7}
MAX_CUE = (
    r"under|below|less\s+than|lesser\s+than|within|up\s*to|upto|max(?:imum)?|"
    r"no\s+more\s+than|not\s+more\s+than|budget(?:\s+(?:of|is))?|cheaper\s+than|<"
)
MIN_CUE = (
    r"above|over|more\s+than|at\s+least|min(?:imum)?|starting(?:\s+(?:at|from))?|"
    r"greater\s+than|>"
)
AROUND_CUE = r"around|about|approx(?:imately)?|roughly|near"
MIN_SUFFIX = r"\+|and\s+above|or\s+more|upwards|onwards"
RANGE_PREFIX = r"(?:between|from)?"
RANGE_SEPARATOR = r"(?:-|–|to|and)"
PRICE_WORDS = r"₹|\brs\b|\binr\b|budget|price"
AROUND_SPREAD = 0.2
MIN_UNLABELLED_RANGE_PRICE = 1000
