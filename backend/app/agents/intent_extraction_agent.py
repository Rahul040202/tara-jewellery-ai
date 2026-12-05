"""Extract product filters from a shopping query: rules first, optional LLM on top."""

import re

from app.constants import intent_patterns as pat
from app.constants.catalog import METAL_PURITIES, STONE_PATTERNS
from app.core.config import settings
from app.llm import chat
from app.llm.prompts import load_prompt
from app.schemas.query_intent import QueryIntent

_SYSTEM_PROMPT = load_prompt("query_intent")
# The LLM fills the core filters only; the rules handle the rest.
# Required keys stop constrained decoding from ending the JSON early.
_LLM_FIELDS = (
    "category", "target_gender", "metal", "metal_purity", "gemstones", "styles", "occasion", "min_price", "max_price",
)
_FULL_SCHEMA = QueryIntent.model_json_schema()
_INTENT_SCHEMA = {
    **_FULL_SCHEMA,
    "properties": {field: _FULL_SCHEMA["properties"][field] for field in _LLM_FIELDS},
    "required": list(_LLM_FIELDS),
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
_BARE_AMOUNT = re.compile(
    r"(?<![\w.])(?:(?:₹|rs\.?|inr)\s*)?(\d[\d,]*(?:\.\d+)?)\s*(k|thousands?|l|lakhs?|lacs?|cr|crores?)?\b"
    rf"(?!\s*(?:{pat.NOT_A_PRICE_AFTER})\b)"
)

_WEIGHT = rf"{pat.WEIGHT_NUMBER}\s*{pat.WEIGHT_UNIT}"
_WEIGHT_RANGE = re.compile(
    rf"(?:between|from)?\s*{pat.WEIGHT_NUMBER}\s*(?:{pat.WEIGHT_UNIT})?\s*{pat.RANGE_SEPARATOR}\s*{_WEIGHT}"
)
_WEIGHT_MAX = re.compile(rf"(?<!\w)(?:{pat.WEIGHT_MAX_CUE})\s*{_WEIGHT}")
_WEIGHT_MIN = re.compile(rf"(?<!\w)(?:{pat.WEIGHT_MIN_CUE})\s*{_WEIGHT}|{_WEIGHT}\s*(?:{pat.MIN_SUFFIX})")
_ANY_WEIGHT = re.compile(_WEIGHT)

_NEGATED = re.compile(rf"\b{pat.NEGATION}$")
_AGE = re.compile(pat.AGE)
_CHAIN = re.compile(rf"\b(?:{pat.CHAIN})\b")
_EAR_RINGS = re.compile(r"\bear\s?rings?\b")
_PLAIN_GOLD = re.compile(rf"\b(?:{pat.PLAIN_GOLD})\b")
_NO_DIAMONDS = re.compile(rf"\b{pat.NEGATION}(?:{pat.GEMSTONE_PATTERNS['Diamond']})\b")
_METAL_COLOURS = re.compile(pat.METAL_COLOURS)
_METAL_TONES = re.compile(pat.METAL_TONE)
_SILVER_LOOK = re.compile(rf"\b(?:{pat.SILVER_LOOK})\b")
_STONE_TYPES = {stone: pattern for pattern, (stone, _) in STONE_PATTERNS.items()}


def _amount(number: str, unit: str | None) -> float:
    value = float(number.replace(",", ""))
    if unit:
        value *= pat.MULTIPLIERS.get(unit.rstrip("s"), 1)
    return value


def _all_matches(text: str, options: dict[str, str]) -> list[str]:
    """Options named in the text and not negated ("no diamonds")."""
    found = []
    for value, pattern in options.items():
        for match in re.finditer(rf"\b(?:{pattern})\b", text):
            if not _NEGATED.search(text[: match.start()]):
                found.append(value)
                break
    return found


def _single_match(text: str, options: dict[str, str]) -> str | None:
    """The single matching option, or None if zero or several match."""
    found = [value for value, pattern in options.items() if re.search(rf"\b(?:{pattern})\b", text)]
    return found[0] if len(found) == 1 else None


def _without(text: str, options: dict[str, str]) -> tuple[str, list[str]]:
    """Text with the named options blanked out, and which were named."""
    found = []
    for label, pattern in options.items():
        text, count = re.subn(rf"\b(?:{pattern})\b", " ", text)
        if count:
            found.append(label)
    return text, found


def _unavailable(text: str) -> tuple[str, list[str]]:
    """Pieces and metals the catalog does not carry, blanked out so "nose ring" is not a ring."""
    text, items = _without(text, pat.UNAVAILABLE_ITEMS)
    metals = _all_matches(_SILVER_LOOK.sub(" ", text), pat.UNAVAILABLE_METALS)
    return text, items + metals


def _categories(text: str) -> list[str]:
    found = [
        category for category, pattern in pat.CATEGORY_PATTERNS.items()
        if re.search(rf"\b(?:{pattern})\b", text)
    ]
    # "ear rings" is earrings, not rings
    if "Rings" in found and "Earrings" in found and not re.search(
        rf"\b(?:{pat.CATEGORY_PATTERNS['Rings']})\b", _EAR_RINGS.sub(" ", text)
    ):
        found.remove("Rings")
    if not found and _CHAIN.search(text):
        found = ["Necklaces"]
    return found


def _gender(text: str) -> str | None:
    for match in _AGE.finditer(text):
        age, unit = match.group(1) or match.group(3), match.group(2) or "years"
        if unit.startswith("month") or int(age) < pat.KIDS_AGE:
            return "Kids"
    return _single_match(text, pat.GENDER_PATTERNS)


def _stones(text: str) -> tuple[list[str], list[str], list[str]]:
    """Gemstone filters, named stone types and the gemstones to leave out."""
    gemstones = _all_matches(text, pat.GEMSTONE_PATTERNS)
    types = [stone for stone in _all_matches(text, _STONE_TYPES) if stone not in pat.STONE_TYPES_AS_GEMSTONE]
    if _PLAIN_GOLD.search(text):
        return [], [], ["Diamond", "Stone"]
    excluded = ["Diamond"] if _NO_DIAMONDS.search(text) else []
    # A named stone is more precise than the "Stone" tag
    if types:
        gemstones = [g for g in gemstones if g != "Stone"]
    return gemstones, types, excluded


def _stone_colours(text: str) -> list[str]:
    colours: list[str] = []
    for pattern, values in pat.STONE_COLOUR_WORDS.values():
        for match in re.finditer(rf"\b(?:{pattern})\b(?!\s+gold\b)", text):
            if not _NEGATED.search(text[: match.start()]):
                colours += [value for value in values if value not in colours]
                break
    return colours


def _metal_colours(text: str) -> list[str]:
    colours = {"white"} if _SILVER_LOOK.search(text) else set()
    for match in _METAL_COLOURS.finditer(text):
        if not _NEGATED.search(text[: match.start()]):
            colours.update("rose" if tone == "pink" else tone for tone in _METAL_TONES.findall(match.group(1)))
    return sorted(colours)


def _first_match(text: str, options: dict[str, str]) -> str | None:
    found = _all_matches(text, options)
    return found[0] if found else None


def _weights(text: str) -> tuple[float | None, float | None, str]:
    """Weight bounds in grams, and the text without them so they are not read as prices."""
    low = high = None
    if match := _WEIGHT_RANGE.search(text):
        low, high = sorted((float(match.group(1)), float(match.group(2))))
    elif match := _WEIGHT_MAX.search(text):
        high = float(match.group(1))
    elif match := _WEIGHT_MIN.search(text):
        low = float(match.group(1) or match.group(2))
    elif match := _ANY_WEIGHT.search(text):
        value = float(match.group(1))
        low, high = round(value * (1 - pat.AROUND_SPREAD), 2), round(value * (1 + pat.AROUND_SPREAD), 2)
    return low, high, _ANY_WEIGHT.sub(" ", text)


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
    # A bare amount ("rings 25k") is a budget
    for match in _BARE_AMOUNT.finditer(cleaned):
        value = _amount(match.group(1), match.group(2))
        looks_like_year = not match.group(2) and 1900 <= value <= 2100 and not re.match(r"₹|rs|inr", match.group(0))
        if value >= pat.MIN_BARE_PRICE and not looks_like_year:
            return None, value
    return None, None


def extract_rule_intent(query: str) -> QueryIntent:
    """Extract catalog filters, price and weight bounds with rules only."""
    text = re.sub(r"\brosegold\b", "rose gold", query.casefold().replace("’", "'"))
    text, unavailable = _unavailable(text)
    min_weight, max_weight, text = _weights(text)
    min_price, max_price = _prices(text)
    if min_price is not None and max_price is not None and min_price > max_price:
        min_price = max_price = None
    categories = _categories(text)
    gemstones, stone_types, exclude_gemstones = _stones(text)
    return QueryIntent.model_validate(
        {
            "category": categories[0] if len(categories) == 1 else None,
            "categories": categories if len(categories) > 1 else [],
            "target_gender": _gender(text),
            "metal": _single_match(text, pat.METAL_PATTERNS),
            "metal_purity": _purity(text),
            "metal_colours": _metal_colours(text),
            "gemstones": gemstones,
            "stone_types": stone_types,
            "stone_colours": _stone_colours(text),
            "exclude_gemstones": exclude_gemstones,
            "look": _single_match(text, pat.LOOK_PATTERNS),
            "sort": _first_match(text, pat.SORT_PATTERNS),
            "min_price": min_price,
            "max_price": max_price,
            "min_weight": min_weight,
            "max_weight": max_weight,
            "unavailable": unavailable,
            "clear": _all_matches(text, pat.CLEAR_PATTERNS),
        }
    )


def conversation_intent(history: list[str]) -> QueryIntent:
    """Filters established by earlier messages; later messages take precedence."""
    context = QueryIntent()
    for message in history:
        context = extract_rule_intent(message).merged_with(context)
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
