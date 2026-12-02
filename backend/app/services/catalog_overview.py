"""Catalog overview reply for "what products do you have?"."""

import re
from typing import Any

from app.services.small_talk import normalize

_ITEMS = (
    r"(?:products?|items?|jewel(?:le)?ry|jewels|pieces|things|stuff|collections?|"
    r"categories|designs|options|range)"
)
_YOU_HAVE = r"(?:do (?:you|u)|(?:you|u)|does (?:the store|tara)) (?:have|sell|offer|carry|got|stock)"
_STORE = r"(?:your|the) (?:catalog(?:ue)?|collection|store|shop|range)"
_CORE = (
    rf"what(?: all| kinds? of| types? of| sort of| sorts of)? {_ITEMS}(?: {_YOU_HAVE})?"
    rf"|what (?:do|can) (?:you|u) (?:have|sell|offer|carry|show(?: me)?)"
    rf"|what(?:'s| is) (?:available|on offer|in {_STORE})"
    rf"|(?:show|list|tell)(?: me)?(?: about)?(?: all| everything| all of)?(?: your| the)? "
    rf"(?:{_ITEMS}|catalog(?:ue)?|everything|what (?:you have|you've got|you got))"
    rf"|what are (?:your|the|all)(?: the)? {_ITEMS}"
    rf"|(?:browse|explore|see) (?:the |your )?(?:catalog(?:ue)?|collection|products|everything)"
    rf"|do (?:you|u) have (?:any )?{_ITEMS}"
)
_LEAD = r"(?:(?:hi|hello|hey|ok(?:ay)?|so|please|pls|can you|could you|tara)\s+)*"
_TRAIL = r"(?:\s+(?:here|today|now|currently|in store|available|please|pls|on sale|for sale))*"
_OVERVIEW = re.compile(rf"^{_LEAD}(?:{_CORE}){_TRAIL}$")


def is_catalog_overview_request(message: str) -> bool:
    """True when the whole message just asks what the store sells."""
    text = normalize(message)
    return bool(text) and len(text) <= 80 and bool(_OVERVIEW.fullmatch(text))


def format_inr(amount: float) -> str:
    """Format with Indian digit grouping: 1474611 -> ₹14,74,611."""
    digits = str(round(amount))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        head = ",".join(re.findall(r"\d{1,2}", head[::-1]))[::-1]
        digits = f"{head},{tail}"
    return f"₹{digits}"


def overview_reply(overview: list[dict[str, Any]]) -> str:
    if not overview:
        return (
            "Our catalogue is being updated right now. Tell me what you're looking for, "
            "like a ring, earrings or a necklace, and I'll check for you."
        )
    total = sum(group["count"] for group in overview)
    lines = []
    for group in overview:
        line = f"- **{group['category']}**: {group['count']:,} pieces"
        if group.get("min_price") is not None:
            line += f", from {format_inr(group['min_price'])}"
        lines.append(line)
    plural = "category" if len(overview) == 1 else "categories"
    return (
        f"We have {total:,} pieces across {len(overview)} {plural}:\n\n"
        + "\n".join(lines)
        + "\n\nAbove are a few bestsellers from each. Which category would you like to "
        "explore? Tell me who it's for, the occasion or your budget and I'll narrow it down."
    )
