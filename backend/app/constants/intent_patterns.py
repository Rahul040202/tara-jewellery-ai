"""Regex vocabulary for reading catalog filters out of customer text."""

from app.constants.catalog import METAL_PURITIES

CATEGORY_PATTERNS = {
    "Bangles": r"bangles?|kadas?",
    "Bracelets": r"bracelets?",
    "Earrings": r"ear\s?rings?|studs?|jhumk(?:a|as|i|is)|hoops?|balis?",
    "Necklaces": r"necklaces?|chokers?|mangalsutras?",
    "Pendants": r"pendants?|lockets?",
    "Rings": r"rings?",
}
GENDER_PATTERNS = {
    "Kids": r"kids?|child|children|baby|babies|toddlers?|boys?|girls?",
    "Women": r"women|woman|womens|ladies|lady|female|feminine|her|she|wife|girlfriend|"
    r"mother|mom|mum|sister|daughter|bride|fiancee",
    "Men": r"men|man|mens|gents|gentlemen|gentleman|male|masculine|him|he|husband|"
    r"boyfriend|father|dad|brother|son|groom|fiance",
    "Unisex": r"unisex",
}
GEMSTONE_PATTERNS = {
    "Diamond": r"diamonds?|solitaires?",
    "Stone": r"stones?|gems?|gemstones?|rub(?:y|ies)|emeralds?|sapphires?|pearls?|"
    r"polki|kundan|navratna",
}
METAL_PATTERNS = {"Gold": r"gold(?:en)?"}
PURITY_UNIT = r"(?:k|kt|karats?|carats?|ct)"
PURITY_PATTERNS = {
    purity: rf"{purity[:-1]}\s*{PURITY_UNIT}" for purity in METAL_PURITIES
}
NEGATION = r"(?:no|without|non|not)[\s-]+(?:\w+\s+)?"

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
