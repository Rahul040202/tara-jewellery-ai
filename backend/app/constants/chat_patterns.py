"""Regex vocabulary for routing chat messages that are not plain product searches."""

from app.constants.catalog import category_list

# Messages about the assistant itself or outside jewellery shopping
META_PATTERNS = {
    "identity": r"who\s+(?:made|built|created|designed)\s+you|are\s+you\s+(?:a\s+)?(?:bot|robot|human|real|person|ai)|"
    r"what(?:'s|\s+is)\s+your\s+name|your\s+name",
    "creative": r"(?:write|compose|tell)\s+(?:me\s+)?(?:a\s+)?(?:poem|story|song|essay|joke|code|program|letter)|joke",
    "off_topic": r"weather|news|cricket|football|match\s+score|politics|stock\s+market|recipes?|cook(?:ing)?|movies?|"
    r"homework|translate|capital\s+of|shoes|sneakers|handbags?|bags?|phones?|mobiles?|laptops?|electronics|perfumes?|cosmetics|make\s?up|furniture|groceries|"
    r"pizza|food|flights?|hotels?|insurance|loans?",
    # The whole message must match
    "decline": r"(?:no|nah|nope)?\s*(?:thanks?|thank\s+you)?\s*(?:no\s+thanks?|no\s+thank\s+you|not\s+now|nothing(?:\s+else)?|"
    r"that'?s\s+(?:all|it)|i'?m\s+(?:good|done|fine)|nope|not\s+interested|just\s+browsing|maybe\s+later)",
}
META_REPLIES = {
    "identity": (
        "I'm Tara, the store's jewellery assistant. I can search the collection by type, gold purity and "
        "colour, stones, budget or occasion, find pieces that look like a photo, and answer questions about "
        "jewellery care and sizing."
    ),
    "creative": (
        "I'm best at jewellery, so I'll leave the writing to others! I can help you find a piece for any "
        "occasion though. What are you shopping for?"
    ),
    "off_topic": (
        "That's outside what I can help with here. I'm the store's jewellery assistant: ask me for "
        f"{category_list('or')}, a budget, an occasion, or questions about "
        "gold and diamonds."
    ),
    "decline": "No problem! I'm here whenever you'd like to look at something else.",
}

# Store policies the assistant has no data for: it defers to the store team
POLICY_PATTERN = (
    r"returns?(?!\s+gifts?)|refunds?|exchanges?|replace(?:ment)?|deliver(?:y|ies)?|shipping|ship|courier|cod|"
    r"cash\s+on\s+delivery|emi|instal+ments?|no[\s-]cost|gold\s+rate|today'?s\s+rate|rate\s+of\s+gold|"
    r"price\s+of\s+gold|making\s+charges?|discounts?|offers?|coupons?|promo|sale|showrooms?|stores?\s+near|"
    r"store\s+(?:location|address|timings?|hours)|branch(?:es)?|opening\s+hours|timings?|buy\s*back|"
    r"old\s+gold|warranty|guarantee|customi[sz](?:e|ation)|engrav(?:e|ing)|resiz(?:e|ing)|"
    r"try\s+at\s+home|order\s+status|track(?:ing)?\s+(?:my\s+)?order|cancel(?:lation)?|payment|pay\s+(?:by|with)"
)
POLICY_REPLY = (
    "I don't have the store's details on that, so I'd rather not guess. The store team can confirm "
    "{topic} for you{contact}. Meanwhile, I'm happy to help you choose a piece."
)
POLICY_TOPICS = {
    r"return|refund|exchange|replace|cancel": "returns, exchanges and cancellations",
    r"deliver|ship|courier|cod|track|order": "delivery and order updates",
    r"emi|instal|no[\s-]cost|payment|pay\s": "payment and EMI options",
    r"gold\s+rate|rate|price\s+of\s+gold|making": "today's gold rate and making charges",
    r"discount|offer|coupon|promo|sale": "current offers",
    r"showroom|store|branch|hours|timing": "store locations and timings",
    r"buy\s*back|old\s+gold|exchange": "old-gold exchange and buy-back",
    r"warranty|guarantee": "warranty terms",
    r"customi|engrav|resiz|try\s+at\s+home": "customisation, engraving and resizing",
}

# A question rather than a request to shop
QUESTION_CUE = r"^(?:how|what|which|why|when|is|are|can|should|does|do\s+i|will|explain|tell\s+me\s+about)\b|\?$|difference"
SHOPPING_CUE = r"\b(?:show|find(?!\s+(?:out\b|(?:my|the)\s+(?:\w+\s+)?size\b))|looking\s+for|want|need|suggest|recommend|buy|do\s+you\s+have|any\s+\w+\s+under)\b"

# Follow-ups that refer to the pieces already shown
MORE_PATTERN = (
    r"^(?:(?:can\s+you\s+|please\s+)?(?:show|load|see|give)\s+(?:me\s+)?)?(?:some\s+)?more"
    r"(?:\s+(?:options|pieces|designs|like\s+(?:these|this|them)|please))?$|"
    r"^(?:next|other\s+options|anything\s+else|what\s+else(?:\s+do\s+you\s+have)?|show\s+(?:me\s+)?others?)$"
)
ORDINAL_WORDS = {
    "first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3,
    "fifth": 4, "5th": 4, "sixth": 5, "6th": 5, "seventh": 6, "7th": 6, "eighth": 7, "8th": 7,
    "ninth": 8, "9th": 8, "tenth": 9, "10th": 9, "last": -1,
}
_ORDINAL = "|".join(ORDINAL_WORDS)
PIECE_NOUN = r"(?:one|ones|piece|pieces|option|item|design|ring|rings|necklace|pendant|bangle|bracelet|earrings?|pair)"
# "the second one", "the 2nd", "first and third", "#2", "option 2"; not "our first anniversary".
# Every group but the last captures an ordinal word; the last captures a number.
ORDINAL_REFERENCE = (
    rf"\b(?:the\s+)?({_ORDINAL})\s+{PIECE_NOUN}\b|"
    rf"\bthe\s+({_ORDINAL})\b(?!\s+(?:time|anniversary|birthday|date|day|year|week|month))|"
    rf"\b({_ORDINAL})(?=\s*(?:(?:and|or|vs)\b|&))|(?:\band|\bor|\bvs|&|,)\s+(?:the\s+)?({_ORDINAL})\b|"
    rf"(?:#|\boption\s+|\bnumber\s+|\bno\.?\s*)(\d{{1,2}})\b"
)
THIS_PIECE = (
    rf"\b(?:this|that|it|its|it's)\s+{PIECE_NOUN}\b|\b(?:is|does|has|was|can)\s+(?:it|this|that)\b|"
    r"\bhow\s+(?:much|heavy|big|long)\s+is\s+(?:it|this|that)\b|\b(?:about|of|for|to|like)\s+(?:it|this|that)\s*$"
)
COMPARE_PATTERN = (
    r"\bcompare\b|\bdifference\s+between\s+(?:them|these|those|the\s+two|the\s+\w+\s+and)|"
    r"\bwhich\s+(?:one\s+)?is\s+better\b|\bwhich\s+(?:one\s+)?should\s+i\b|\bvs\.?\b|\bversus\b"
)
SIMILAR_PATTERN = r"\b(?:similar|more\s+like|same\s+(?:style|design|look)|looks?\s+like|like\s+(?:this|that|it|the\s+\w+\s+one))\b"
MATCHING_SET_PATTERN = (
    r"\b(?:complete\s+(?:the|my)\s+(?:set|look)|what\s+goes\s+with|pair\s+with|"
    r"matching\s+(?:pieces?|set|earrings?|bangles?|rings?|necklace)|"
    r"goes?\s+with\s+(?:this|it|that)|accessories?\s+for\s+(?:this|it)|"
    r"complement(?:s|ing)?|complete\s+(?:this|my)\s+(?:jewellery|jewelry|outfit))\b"
)

# Spec questions answered straight from the catalog record
DETAIL_FIELDS = {
    "price": r"price|cost|how\s+much(?!.*\bweigh)|expensive|cheap",
    "weight": r"weigh|weight|heavy|grams?",
    "purity": r"purity|karat|carat|\d+\s*k(?:t)?\b|pure",
    "stones": r"diamonds?|stones?|gems?|rub(?:y|ies)|emeralds?|pearls?|sapphires?",
    "metal_colour": r"colou?r|rose|yellow|white",
    "size": r"size|length|dimensions?|big|small|wide",
    "gender": r"\bmen\b|\bwomen\b|\bhim\b|\bher\b|unisex|kids?",
}

# Relative changes to the previous results
REFINEMENTS = {
    "cheaper": r"cheaper|less\s+expensive|more\s+affordable|lower\s+(?:price|budget)|too\s+expensive|budget[\s-]friendly",
    "pricier": r"pricier|more\s+expensive|more\s+premium|higher\s+(?:price|budget)|more\s+luxurious|luxury",
    "lighter": r"lighter|less\s+heavy|more\s+delicate|daintier|more\s+understated|smaller|subtle",
    "heavier": r"heavier|bolder|more\s+statement|statement\s+piece|bigger|grander|chunkier",
}

# Words that make a message about jewellery, so not off-topic
JEWELLERY_WORDS = (
    r"jewel(?:le)?ry|jewels?|ornaments?|pieces?|designs?|collection|catalog(?:ue)?|gold|diamonds?|gems?|"
    r"stones?|platinum|silver|gift|present|wedding|anniversary|birthday|engagement|bridal|festive"
)
# ...and words of shopping, used to decide whether to show cards
SHOPPING_WORDS = (
    rf"{JEWELLERY_WORDS}|party|office|daily|wear|traditional|modern|show|find|looking|want|need|suggest|"
    r"recommend|buy|something|anything|options?"
)
