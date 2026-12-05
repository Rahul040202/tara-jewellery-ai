"""Every per-category table must cover exactly the catalog's categories."""

import re
from pathlib import Path

from app.agents.embedding.image_embedding_agent import CATEGORY_PROMPTS
from app.constants.catalog import CATEGORIES, category_list
from app.constants.intent_patterns import CATEGORY_PATTERNS
from app.llm.prompts import load_prompt
from app.services.image_search_service import _COMPLEMENTS

LOWER = {category.lower() for category in CATEGORIES}
PHOTO_JS = Path(__file__).resolve().parents[2] / "app" / "static" / "js" / "photo.js"


def test_category_list_reads_as_prose():
    assert category_list() == "rings, earrings, necklaces, pendants, bangles and bracelets"
    assert category_list("or").endswith("bangles or bracelets")


def test_category_patterns_cover_every_category():
    assert set(CATEGORY_PATTERNS) == set(CATEGORIES)


def test_image_prompts_cover_every_category():
    assert set(CATEGORY_PROMPTS) == LOWER


def test_matching_set_complements_cover_every_category():
    assert set(_COMPLEMENTS) == LOWER
    for category, complements in _COMPLEMENTS.items():
        assert set(complements) <= set(CATEGORIES)
        assert category.title() not in complements


def test_store_prompt_names_every_category():
    prompt = load_prompt("jewellery_qa").lower()
    assert all(category in prompt for category in LOWER)


def test_frontend_category_list_matches():
    match = re.search(r"const CATEGORIES = \[([^\]]*)\]", PHOTO_JS.read_text())
    assert match
    assert re.findall(r"'(\w+)'", match.group(1)) == [category.lower() for category in CATEGORIES]
