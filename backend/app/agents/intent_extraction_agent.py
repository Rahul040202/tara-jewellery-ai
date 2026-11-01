"""Extract typed product filters from a natural language shopping query."""

from app.llm import chat
from app.llm.prompts import load_prompt
from app.schemas.query_intent import QueryIntent

_SYSTEM_PROMPT = load_prompt("query_intent")
_INTENT_SCHEMA = QueryIntent.model_json_schema()


async def extract_query_intent(query: str) -> QueryIntent:
    """Use Ollama structured output constrained by the product intent schema."""
    response = await chat(
        [
            {"role": "system", "content": f"{_SYSTEM_PROMPT}\n/no_think"},
            {
                "role": "user",
                "content": f"Customer query:\n{query}",
            },
        ],
        format=_INTENT_SCHEMA,
        options={"temperature": 0},
    )
    return QueryIntent.model_validate_json(response)
