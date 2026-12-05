"""Extract product filters from a shopping query: rules first, optional LLM on top."""

from app.core.config import settings
from app.domain.intent_rules import extract_rule_intent
from app.domain.query_intent import QueryIntent
from app.llm import chat
from app.llm.prompts import load_prompt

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
