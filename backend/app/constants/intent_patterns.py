"""Regex vocabulary for reading catalog filters out of customer text."""

from app.constants.catalog import METAL_PURITIES

CATEGORY_PATTERNS = {
    "Bangles": r"bangles?|kadas?",
    "Bracelets": r"bracelets?",
    "Earrings": r"ear\s?rings?|studs?|jhumk(?:a|as|i|is)|hoops?|balis?",
    "Necklaces": r"necklaces?|chokers?|mangalsutras?|haarams?|harams?",
    "Pendants": r"pendants?|lockets?",
    "Rings": r"rings?|bands?",
}
# A chain is a necklace unless another piece is named ("chain bracelet")
CHAIN = r"chains?"
# Pieces and metals the catalog does not carry: label -> pattern
UNAVAILABLE_ITEMS = {
    "anklets": r"anklets?|payals?|paayals?",
    "nose pins": r"nose\s*(?:pins?|rings?|studs?)|nath",
    "toe rings": r"toe\s*rings?|bichiya|metti",
    "maang tikka": r"maa?ng\s*tikk?as?|tikk?as?",
    "brooches": r"brooch(?:es)?",
    "cufflinks": r"cuff\s*links?",
    "watches": r"watch(?:es)?(?:\s+(?:bands?|straps?))?",
    "hair accessories": r"tiaras?|hair\s*(?:pins?|clips?|bands?|accessories)",
    "waist chains": r"waist\s*(?:belts?|chains?)|kamarbandh?|oddiyanam",
    "armlets": r"armlets?|bajubandh?",
}
UNAVAILABLE_METALS = {
    "silver": r"silver|sterling",
    "platinum": r"platinum",
    "other metals": r"titanium|brass|copper|stainless\s+steel|artificial|imitation|fashion\s+jewel(?:le)?ry",
}
# "silver colour" means white gold, which the catalog has
SILVER_LOOK = r"silver[\s-]*(?:colou?r(?:ed)?|tone[d]?|look(?:ing)?|finish)"
GENDER_PATTERNS = {
    "Kids": r"kids?|child|children|baby|babies|toddlers?|boys?|girls?",
    "Women": r"women|woman|womens|ladies|lady|female|feminine|her|she|wife|girlfriend|"
    r"mother|mom|mum|sister|daughter|bride|fiancee",
    "Men": r"men|man|mens|gents|gentlemen|gentleman|male|masculine|him|he|husband|"
    r"boyfriend|father|dad|brother|son|groom|fiance",
    "Unisex": r"unisex",
}
# An age under this is a child
KIDS_AGE = 13
AGE = r"(\d{1,2})[\s-]*(yrs?|years?|months?)[\s-]*olds?\b|\baged?\s+(\d{1,2})\b"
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
NEGATION = r"(?:no|without|non|not|avoid|except|minus)[\s-]+(?:\w+\s+)?"
# Plain metal: neither diamonds nor stones
PLAIN_GOLD = r"plain\s+gold|only\s+gold|just\s+gold|all\s+gold|no\s+(?:stones?|gems?|gemstones?)|without\s+(?:any\s+)?(?:stones?|gems?|gemstones?)"

# Gold colours; "yellow and white gold" names two
METAL_TONE = r"(?:yellow|rose|pink|white)"
METAL_COLOURS = rf"\b((?:{METAL_TONE}[\s,/&-]*(?:(?:and|or)\s+)?)+)gold\b"
# Stone colours a shopper asks for; red and pink look alike in photos, so each brings the other
STONE_COLOUR_WORDS = {
    "red": (r"red|maroon|crimson|ruby[\s-]red", ("red", "pink")),
    "pink": (r"pink", ("pink", "red")),
    "green": (r"green|emerald[\s-]green", ("green",)),
    "blue": (r"blue|navy|sapphire[\s-]blue", ("blue",)),
    "purple": (r"purple|violet|lavender", ("purple",)),
    "black": (r"black", ("black",)),
    "multi": (r"multi[\s-]?colou?r(?:ed)?|colou?rful|rainbow", ("multi",)),
}
# Stone types implied by the Diamond filter instead
STONE_TYPES_AS_GEMSTONE = {"diamond"}

LOOK_PATTERNS = {
    "traditional": r"traditional|ethnic|temple|antique|kundan|polki|jhumk(?:a|as|i|is)|nakshi|meenakari|"
    r"filigree|heritage|south\s+indian|desi",
    "modern": r"modern|contemporary|minimal(?:ist|istic)?|sleek|trendy|western|geometric|chic|office|work\s*wear",
}
SORT_PATTERNS = {
    "price_asc": r"cheapest|lowest\s+price[d]?|least\s+expensive|most\s+affordable|low(?:est)?\s+to\s+high(?:est)?|"
    r"inexpensive|affordable|cheap|budget[\s-]friendly|economical|pocket[\s-]friendly",
    "price_desc": r"most\s+expensive|costliest|priciest|highest\s+price[d]?|high(?:est)?\s+to\s+low(?:est)?|"
    r"premium|luxury|luxurious|high[\s-]end|exclusive",
    "weight_asc": r"lightest|light[\s-]?weight|featherweight|least\s+heavy|feather[\s-]light",
    "weight_desc": r"heaviest|heavy|heavyweight|chunky|bulky",
}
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
