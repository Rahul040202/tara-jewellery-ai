"""Patterns and reply copy for "what products do you have?"."""

MAX_MESSAGE_CHARS = 80
ITEMS = (
    r"(?:products?|items?|jewel(?:le)?ry|jewels|pieces|things|stuff|collections?|"
    r"categories|designs|options|range)"
)
YOU_HAVE = r"(?:do (?:you|u)|(?:you|u)|does (?:the store|tara)) (?:have|sell|offer|carry|got|stock)"
STORE = r"(?:your|the) (?:catalog(?:ue)?|collection|store|shop|range)"
CORE = (
    rf"what(?: all| kinds? of| types? of| sort of| sorts of)? {ITEMS}(?: {YOU_HAVE})?"
    rf"|what (?:do|can) (?:you|u) (?:have|sell|offer|carry|show(?: me)?)"
    rf"|what(?:'s| is) (?:available|on offer|in {STORE})"
    rf"|(?:show|list|tell)(?: me)?(?: about)?(?: all| everything| all of)?(?: your| the)? "
    rf"(?:{ITEMS}|catalog(?:ue)?|everything|what (?:you have|you've got|you got))"
    rf"|what are (?:your|the|all)(?: the)? {ITEMS}"
    rf"|(?:browse|explore|see) (?:the |your )?(?:catalog(?:ue)?|collection|products|everything)"
    rf"|do (?:you|u) have (?:any )?{ITEMS}"
)
LEAD = r"(?:(?:hi|hello|hey|ok(?:ay)?|so|please|pls|can you|could you|tara)\s+)*"
TRAIL = r"(?:\s+(?:here|today|now|currently|in store|available|please|pls|on sale|for sale))*"

EMPTY_REPLY = (
    "Our catalogue is being updated right now. Tell me what you're looking for, "
    "like a ring, earrings or a necklace, and I'll check for you."
)
HEADER = "We have {total} pieces across {count} {noun}:\n\n"
CATEGORY_LINE = "- **{category}**: {count} pieces"
PRICE_FROM = ", from {price}"
FOOTER = (
    "\n\nAbove are a few bestsellers from each. Which category would you like to "
    "explore? Tell me who it's for, the occasion or your budget and I'll narrow it down."
)
