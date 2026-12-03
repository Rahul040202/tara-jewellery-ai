"""Extract product filters from a shopping query: rules first, optional LLM on top."""

import re

from app.constants import intent_patterns as pat
from app.constants.catalog import METAL_PURITIES
from app.core.config import settings
from app.llm import chat
from app.llm.prompts import load_prompt
from app.schemas.query_intent import QueryIntent

_SYSTEM_PROMPT = load_prompt("query_intent")
# Required keys stop constrained decoding from ending the JSON early.
_INTENT_SCHEMA = {
    **QueryIntent.model_json_schema(),
    "required": list(QueryIntent.model_fields),
}

_PURITY = re.compile(
    rf"\b({'|'.join(p[:-1] for p in METAL_PURITIES)})\s*{pat.PURITY_UNIT}\b"
)
_RANGE = re.compile(
    rf"{pat.RANGE_PREFIX}\s*{pat.AMOUNT}\s*{pat.RANGE_SEPARATOR}\s*{pat.AMOUNT}"
)
_MAX_PRICE = re.compile(rf"\b(?:{pat.MAX_CUE})\s*{pat.AMOUNT}")
_MIN_PRICE = re.compile(rf"\b(?:{pat.MIN_CUE})\s*{pat.AMOUNT}")
_MIN_PRICE_SUFFIX = re.compile(rf"{pat.AMOUNT}\s*(?:{pat.MIN_SUFFIX})")
_AROUND_PRICE = re.compile(rf"\b(?:{pat.AROUND_CUE})\s*{pat.AMOUNT}")
_PRICE_CUE_BEFORE = re.compile(
    rf"(?:\b(?:{pat.MAX_CUE}|{pat.MIN_CUE}|{pat.AROUND_CUE}|rs\.?|inr|between|from|to|and)|₹|-)\s*$"
)
_RANGE_LEAD = re.compile(r"\s*(?:between|from)")
_PRICE_WORDS = re.compile(pat.PRICE_WORDS)
_BARE_K_AMOUNT = re.compile(r"\d+\s*k")


def _amount(number: str, unit: str | None) -> float:
    value = float(number.replace(",", ""))
    if unit:
        value *= pat.MULTIPLIERS.get(unit.rstrip("s"), 1)
    return value


def _single_match(text: str, options: dict[str, str]) -> str | None:
    """The single matching option, or None if zero or several match."""
    found = [value for value, pattern in options.items() if re.search(rf"\b(?:{pattern})\b", text)]
    return found[0] if len(found) == 1 else None


def _is_price_shorthand(text: str, match: re.Match[str]) -> bool:
    """"under 22k" means ₹22,000; "22k gold" or "22 karat" means purity."""
    return bool(
        _BARE_K_AMOUNT.fullmatch(match.group(0))
        and _PRICE_CUE_BEFORE.search(text[: match.start()])
    )


def _purity(text: str) -> str | None:
    for match in _PURITY.finditer(text):
        if not _is_price_shorthand(text, match):
            return f"{match.group(1)}K"
    return None


def _prices(text: str) -> tuple[float | None, float | None]:
    # Strip purity tokens so "22k gold" isn't read as ₹22,000.
    cleaned = _PURITY.sub(
        lambda match: match.group(0) if _is_price_shorthand(text, match) else " ",
        text,
    )
    if match := _RANGE.search(cleaned):
        low, high = _amount(match.group(1), match.group(2)), _amount(match.group(3), match.group(4))
        looks_like_price = (
            _RANGE_LEAD.match(match.group(0))
            or match.group(2)
            or match.group(4)
            or min(low, high) >= pat.MIN_UNLABELLED_RANGE_PRICE
            or _PRICE_WORDS.search(cleaned)
        )
        if looks_like_price:
            return min(low, high), max(low, high)
    if match := _MAX_PRICE.search(cleaned):
        return None, _amount(match.group(1), match.group(2))
    if match := _MIN_PRICE.search(cleaned) or _MIN_PRICE_SUFFIX.search(cleaned):
        return _amount(match.group(1), match.group(2)), None
    if match := _AROUND_PRICE.search(cleaned):
        value = _amount(match.group(1), match.group(2))
        return round(value * (1 - pat.AROUND_SPREAD)), round(value * (1 + pat.AROUND_SPREAD))
    return None, None


def extract_rule_intent(query: str) -> QueryIntent:
    """Extract catalog filters and price bounds with rules only."""
    text = query.casefold().replace("’", "'")
    gemstones = [
        value
        for value, pattern in pat.GEMSTONE_PATTERNS.items()
        if re.search(rf"\b(?:{pattern})\b", text)
        and not re.search(rf"\b{pat.NEGATION}(?:{pattern})\b", text)
    ]
    min_price, max_price = _prices(text)
    if min_price is not None and max_price is not None and min_price > max_price:
        min_price = max_price = None
    return QueryIntent.model_validate(
        {
            "category": _single_match(text, pat.CATEGORY_PATTERNS),
            "target_gender": _single_match(text, pat.GENDER_PATTERNS),
            "metal": _single_match(text, pat.METAL_PATTERNS),
            "metal_purity": _purity(text),
            "gemstones": gemstones,
            "min_price": min_price,
            "max_price": max_price,
        }
    )


def conversation_intent(history: list[str]) -> QueryIntent:
    """Filters established by earlier messages; later messages take precedence."""
    context = QueryIntent()
    for message in history:
        context = extract_rule_intent(message).filled_from(context)
    return context


async def _extract_llm_intent(query: str) -> QueryIntent:
    response = await chat(
        [
            {"role": "system", "content": f"{_SYSTEM_PROMPT}\n/no_think"},
            {"role": "user", "content": f"Customer query:\n{query}"},
        ],
        format=_INTENT_SCHEMA,
        options={"temperature": 0, "num_predict": 256},
    )
    return QueryIntent.model_validate_json(response).grounded_in(query)


async def extract_query_intent(query: str, *, use_llm: bool | None = None) -> QueryIntent:
    """Rule-based filters, optionally filled in by the LLM."""
    rules = extract_rule_intent(query)
    if not (settings.llm_intent_extraction if use_llm is None else use_llm):
        return rules
    return rules.filled_from(await _extract_llm_intent(query))
