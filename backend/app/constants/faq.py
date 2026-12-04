"""General jewellery questions the assistant answers without searching the catalog.

Each topic: a pattern that names it, and the answer. Store policies are not here; see
POLICY_PATTERN in chat_patterns.py.
"""

FAQ = {
    "purity": (
        r"(?:difference|better|vs|versus|between).*\d+\s*k|\d+\s*k.*(?:difference|better|vs|versus|durable|daily)|"
        r"what\s+(?:is|does)\s+\d+\s*(?:k|kt|karat|carat)|karat|carat\s+gold|purity\s+(?:mean|of)|916|750|585",
        "Gold purity is measured in karats (K): 24K is about 99.9% gold, 22K is 91.6% (stamped 916), "
        "18K is 75% (750), 14K is 58.5% (585) and 9K is 37.5% (375). Higher karat gold has a richer "
        "yellow colour but is softer, which is why 22K is popular for traditional plain-gold pieces. "
        "18K and 14K are harder, hold diamonds and stones more securely and suit everyday wear.",
    ),
    "hallmark": (
        r"hallmark|\bbis\b|huid|is\s+(?:it|the\s+gold)\s+(?:genuine|real|pure)|authentic(?:ity)?|certif",
        "In India, gold jewellery is hallmarked by the Bureau of Indian Standards (BIS). A hallmark shows "
        "the BIS logo, the purity grade (for example 22K916 or 18K750) and a six-character HUID code that "
        "is unique to the piece. You can check a HUID in the BIS CARE app. For diamond grading "
        "certificates on a specific piece, the store team can confirm what comes with it.",
    ),
    "care": (
        r"clean|polish|tarnish|care\s+(?:for|of)|take\s+care|maintain|maintenance|store\s+(?:my|it|them|jewel)|storage|shine",
        "To keep jewellery looking its best: clean gold with lukewarm water and a drop of mild soap, using a "
        "soft brush around stones, then rinse and dry with a lint-free cloth. Put perfume, lotion and "
        "hairspray on before your jewellery, and take it off for swimming, the gym and cleaning. Store "
        "pieces separately in soft pouches so they don't scratch each other. Pearls only need a wipe "
        "with a soft damp cloth; don't soak them. It's worth having the settings of stone pieces "
        "checked now and then.",
    ),
    "ring_size": (
        r"ring\s+size|finger\s+size|measure\s+(?:my\s+)?finger|size\s+(?:of\s+)?(?:my\s+)?ring|what\s+size\s+ring|ring\s+sizing",
        "Our rings list their size as the inner diameter in millimetres (for example 16.8 MM). The easiest "
        "way to find yours is to measure straight across the inside of a ring that already fits that "
        "finger. You can also wrap a thin strip of paper around the base of the finger, mark where it "
        "meets, and divide that length by 3.14 to get the diameter. Measure at the end of the day, "
        "when fingers are slightly larger.",
    ),
    "bangle_size": (
        r"bangle\s+size|bracelet\s+size|wrist\s+size|measure\s+(?:my\s+)?(?:wrist|hand)|size\s+of\s+(?:a\s+)?bangle",
        "Bangle sizes here are the inner diameter in millimetres. A bangle has to slip over your hand, so "
        "measure an existing bangle that fits across the inside, or bring your thumb towards your little "
        "finger and measure across the widest part of the hand. For bracelets, measure your wrist and "
        "add about 1.5 to 2 cm for a comfortable fit.",
    ),
    "metal_colours": (
        r"rose\s+gold\s+(?:vs|or|versus)|(?:yellow|white|rose)\s+gold\s+(?:vs|or|versus)|what\s+is\s+(?:rose|white)\s+gold|"
        r"difference\s+between\s+(?:yellow|white|rose)|does\s+white\s+gold\s+fade",
        "All three are real gold mixed with other metals. Yellow gold is the classic warm colour. Rose gold "
        "gets its pink tone from copper and is slightly harder. White gold is alloyed with white metals and "
        "usually plated with rhodium for a bright finish; the plating can wear over the years and can "
        "be redone. The karat (purity) is the same idea for every colour.",
    ),
    "diamonds": (
        r"4\s*cs|four\s+cs|diamond\s+(?:clarity|colou?r|cut|grade|grading|quality)|clarity|vvs|vs1|vs2|si1|si2|"
        r"lab[\s-]?grown|natural\s+diamonds?|real\s+diamonds?|solitaire\s+(?:mean|is)",
        "Diamonds are graded on the 4Cs: cut (how well it reflects light), colour (D is colourless, and "
        "the further down the alphabet the warmer the tint), clarity (from FL/IF, flawless, through "
        "VVS and VS to SI and I, with more visible inclusions) and carat (weight). Lab-grown and natural "
        "diamonds are the same material; they differ in origin and price. Each piece's description "
        "here mentions its clarity where known.",
    ),
    "daily_wear": (
        r"daily\s+wear|everyday\s+wear|wear\s+(?:it\s+)?(?:every\s*day|daily)|office\s+wear\s+tips|durable",
        "For everyday wear, 18K or 14K gold is a good choice because it's harder than 22K and holds stones "
        "securely. Lightweight pieces with smooth edges and secure settings (studs, slim bands, small "
        "pendants) are the most comfortable and least likely to catch on clothes. "
        "Ask me for \"lightweight 18K earrings\" to see some.",
    ),
}
