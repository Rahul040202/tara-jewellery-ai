"""Catalog overview reply for "what products do you have?"."""

import re
from typing import Any

from app.constants.catalog_overview import (
    CATEGORY_LINE,
    CORE,
    EMPTY_REPLY,
    FOOTER,
    HEADER,
    LEAD,
    MAX_MESSAGE_CHARS,
    PRICE_FROM,
    TRAIL,
)
from app.services.small_talk import normalize

_OVERVIEW = re.compile(rf"^{LEAD}(?:{CORE}){TRAIL}$")


def is_catalog_overview_request(message: str) -> bool:
    """True when the whole message just asks what the store sells."""
    text = normalize(message)
    return bool(text) and len(text) <= MAX_MESSAGE_CHARS and bool(_OVERVIEW.fullmatch(text))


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
        return EMPTY_REPLY
    lines = []
    for group in overview:
        line = CATEGORY_LINE.format(category=group["category"], count=f"{group['count']:,}")
        if group.get("min_price") is not None:
            line += PRICE_FROM.format(price=format_inr(group["min_price"]))
        lines.append(line)
    header = HEADER.format(
        total=f"{sum(group['count'] for group in overview):,}",
        count=len(overview),
        noun="category" if len(overview) == 1 else "categories",
    )
    return header + "\n".join(lines) + FOOTER
