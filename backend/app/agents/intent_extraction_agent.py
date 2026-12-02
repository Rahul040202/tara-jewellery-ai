"""Extract product filters from a shopping query: rules first, optional LLM on top."""

import re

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

_CATEGORY = {
    "Bangles": r"bangles?|kadas?",
    "Bracelets": r"bracelets?",
    "Earrings": r"ear\s?rings?|studs?|jhumk(?:a|as|i|is)|hoops?|balis?",
    "Necklaces": r"necklaces?|chokers?|mangalsutras?",
    "Pendants": r"pendants?|lockets?",
    "Rings": r"rings?",
}
_GENDER = {
    "Kids": r"kids?|child|children|baby|babies|toddlers?|boys?|girls?",
    "Women": r"women|woman|womens|ladies|lady|female|feminine|her|she|wife|girlfriend|"
    r"mother|mom|mum|sister|bride|fiancee",
    "Men": r"men|man|mens|gents|gentlemen|gentleman|male|masculine|him|he|husband|"
    r"boyfriend|father|dad|brother|groom|fiance",
    "Unisex": r"unisex",
}
_GEMSTONES = {
    "Diamond": r"diamonds?|solitaires?",
    "Stone": r"stones?|gems?|gemstones?|rub(?:y|ies)|emeralds?|sapphires?|pearls?|"
    r"polki|kundan|navratna",
}
_NEGATION = r"(?:no|without|non|not)[\s-]+(?:\w+\s+)?"

_AMOUNT = r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousands?|l|lakhs?|lacs?|cr|crores?)?\b"
_MULTIPLIERS = {"k": 1e3, "thousand": 1e3, "l": 1e5, "lakh": 1e5, "lac": 1e5, "cr": 1e7, "crore": 1e7}
_MAX_CUE = r"under|below|less\s+than|lesser\s+than|within|up\s*to|upto|max(?:imum)?|" \
    r"no\s+more\s+than|not\s+more\s+than|budget(?:\s+(?:of|is))?|cheaper\s+than|<"
_MIN_CUE = r"above|over|more\s+than|at\s+least|min(?:imum)?|starting(?:\s+(?:at|from))?|" \
    r"greater\s+than|>"
_AROUND_CUE = r"around|about|approx(?:imately)?|roughly|near"
_RANGE = re.compile(
    rf"(?:between|from)?\s*{_AMOUNT}\s*(?:-|–|to|and)\s*{_AMOUNT}"
)
_PURITY = re.compile(r"\b(9|14|18|22)\s*(?:k|kt|karats?|carats?|ct)\b")
_PRICE_CUE_BEFORE = re.compile(
    rf"(?:\b(?:{_MAX_CUE}|{_MIN_CUE}|{_AROUND_CUE}|rs\.?|inr|between|from|to|and)|₹|-)\s*$"
)


def _amount(number: str, unit: str | None) -> float:
    value = float(number.replace(",", ""))
    if unit:
        unit = unit.rstrip("s")
        value *= _MULTIPLIERS.get(unit, 1)
    return value


def _single_match(text: str, options: dict[str, str]) -> str | None:
    """The single matching option, or None if zero or several match."""
    found = [value for value, pattern in options.items() if re.search(rf"\b(?:{pattern})\b", text)]
    return found[0] if len(found) == 1 else None


def _is_price_shorthand(text: str, match: re.Match[str]) -> bool:
    """"under 22k" means ₹22,000; "22k gold" or "22 karat" means purity."""
    return bool(
        re.fullmatch(r"\d+\s*k", match.group(0))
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
            re.match(r"\s*(?:between|from)", match.group(0))
            or match.group(2)
            or match.group(4)
            or min(low, high) >= 1000
            or re.search(r"₹|\brs\b|\binr\b|budget|price", cleaned)
        )
        if looks_like_price:
            return min(low, high), max(low, high)
    if match := re.search(rf"\b(?:{_MAX_CUE})\s*{_AMOUNT}", cleaned):
        return None, _amount(match.group(1), match.group(2))
    if match := re.search(rf"\b(?:{_MIN_CUE})\s*{_AMOUNT}", cleaned):
        return _amount(match.group(1), match.group(2)), None
    if match := re.search(rf"{_AMOUNT}\s*(?:\+|and\s+above|or\s+more|upwards|onwards)", cleaned):
        return _amount(match.group(1), match.group(2)), None
    if match := re.search(rf"\b(?:{_AROUND_CUE})\s*{_AMOUNT}", cleaned):
        value = _amount(match.group(1), match.group(2))
        return round(value * 0.8), round(value * 1.2)
    return None, None


def extract_rule_intent(query: str) -> QueryIntent:
    """Extract catalog filters and price bounds with rules only."""
    text = query.casefold().replace("’", "'")
    gemstones = [
        value
        for value, pattern in _GEMSTONES.items()
        if re.search(rf"\b(?:{pattern})\b", text)
        and not re.search(rf"\b{_NEGATION}(?:{pattern})\b", text)
    ]
    min_price, max_price = _prices(text)
    if min_price is not None and max_price is not None and min_price > max_price:
        min_price = max_price = None
    return QueryIntent.model_validate(
        {
            "category": _single_match(text, _CATEGORY),
            "target_gender": _single_match(text, _GENDER),
            "metal": "Gold" if re.search(r"\bgold(?:en)?\b", text) else None,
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
            {
                "role": "user",
                "content": f"Customer query:\n{query}",
            },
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
