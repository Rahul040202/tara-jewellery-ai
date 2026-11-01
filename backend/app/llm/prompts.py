"""Load prompt text resources for LLM-backed agents."""

from functools import lru_cache
from pathlib import Path

_PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    """Read a named UTF-8 prompt from ``app/prompts``."""
    if not name.replace("_", "").isalnum():
        raise ValueError("Prompt names may contain only letters, numbers, and underscores")

    prompt_path = _PROMPT_DIR / f"{name}.txt"
    try:
        return prompt_path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as error:
        raise FileNotFoundError(f"Prompt resource not found: {prompt_path.name}") from error
