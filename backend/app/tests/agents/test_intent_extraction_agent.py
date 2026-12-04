"""Tests for extracting structured product intent from customer queries."""

from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from app.agents import intent_extraction_agent
from app.schemas.query_intent import QueryIntent


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query, response, expected",
    [
        ("22k gold bangles for women", '{"category":"Bangles","target_gender":"Women","metal":"Gold","metal_purity":"22K"}', {"category": "Bangles", "target_gender": "Women", "metal": "Gold", "metal_purity": "22K"}),
        ("diamond rings for men", '{"category":"Rings","target_gender":"Men","gemstones":["Diamond"]}', {"category": "Rings", "target_gender": "Men", "gemstones": ["Diamond"]}),
        ("small gold earrings for kids", '{"category":"Earrings","target_gender":"Kids","metal":"Gold"}', {"category": "Earrings", "target_gender": "Kids", "metal": "Gold"}),
        ("a necklace for women", '{"category":"Necklaces","target_gender":"Women"}', {"category": "Necklaces", "target_gender": "Women"}),
        ("gold pendant under 10k", '{"category":"Pendants","metal":"Gold","max_price":10000}', {"category": "Pendants", "metal": "Gold", "max_price": 10000}),
        ("bracelets between 5k and 20k", '{"category":"Bracelets","min_price":5000,"max_price":20000}', {"category": "Bracelets", "min_price": 5000, "max_price": 20000}),
        ("22k gold rings", '{"category":"Rings","metal":"Gold","metal_purity":"22K"}', {"category": "Rings", "metal": "Gold", "metal_purity": "22K"}),
        ("18k diamond earrings", '{"category":"Earrings","metal_purity":"18K","gemstones":["Diamond"]}', {"category": "Earrings", "metal_purity": "18K", "gemstones": ["Diamond"]}),
        ("14k gold necklace for her", '{"category":"Necklaces","target_gender":"Women","metal":"Gold","metal_purity":"14K"}', {"category": "Necklaces", "target_gender": "Women", "metal": "Gold", "metal_purity": "14K"}),
        ("9k gold bracelet below 25K", '{"category":"Bracelets","metal":"Gold","metal_purity":"9K","max_price":25000}', {"category": "Bracelets", "metal": "Gold", "metal_purity": "9K", "max_price": 25000}),
        ("diamond pendant for a special occasion", '{"category":"Pendants","gemstones":["Diamond"],"occasion":["Special Occasion"]}', {"category": "Pendants", "gemstones": ["Diamond"], "occasion": ["Special Occasion"]}),
        ("everyday earrings under 8000", '{"category":"Earrings","occasion":["Everyday Wear"],"max_price":8000}', {"category": "Earrings", "occasion": ["Everyday Wear"], "max_price": 8000}),
        ("bridal necklace with stones", '{"category":"Necklaces","gemstones":["Stone"],"occasion":["Bridal Wear"]}', {"category": "Necklaces", "gemstones": ["Stone"], "occasion": ["Bridal Wear"]}),
        ("modern style bangles", '{"category":"Bangles","styles":["Modern"]}', {"category": "Bangles", "styles": ["Modern"], "look": "modern"}),
        ("traditional gold earrings for women", '{"category":"Earrings","target_gender":"Women","metal":"Gold","styles":["Traditional"]}', {"category": "Earrings", "target_gender": "Women", "metal": "Gold", "styles": ["Traditional"], "look": "traditional"}),
        ("unisex gold pendant", '{"category":"Pendants","target_gender":"Unisex","metal":"Gold"}', {"category": "Pendants", "target_gender": "Unisex", "metal": "Gold"}),
        ("rings from 10000 upwards", '{"category":"Rings","min_price":10000}', {"category": "Rings", "min_price": 10000}),
        ("show me jewelry", '{"gemstones":[],"styles":[],"occasion":[]}', {}),
        ("gold bangles with diamonds below 75000", '{"category":"Bangles","metal":"Gold","gemstones":["Diamond"],"max_price":75000}', {"category": "Bangles", "metal": "Gold", "gemstones": ["Diamond"], "max_price": 75000}),
        ("silver earrings", '{"category":"Earrings","gemstones":[],"styles":[],"occasion":[]}', {"category": "Earrings", "unavailable": ["silver"]}),
    ],
)
async def test_extract_query_intent_cases(query, response, expected, monkeypatch):
    mock_chat = AsyncMock(return_value=response)
    monkeypatch.setattr(intent_extraction_agent, "chat", mock_chat)

    result = await intent_extraction_agent.extract_query_intent(query, use_llm=True)

    assert result == QueryIntent(**expected)
    mock_chat.assert_awaited_once()
    messages = mock_chat.await_args.args[0]
    assert messages[0]["role"] == "system"
    assert "/no_think" in messages[0]["content"]
    assert messages[1] == {
        "role": "user",
        "content": f"Customer query:\n{query}",
    }
    assert mock_chat.await_args.kwargs["format"] == intent_extraction_agent._INTENT_SCHEMA
    # The LLM fills the core filters; the rules handle the rest
    assert set(intent_extraction_agent._INTENT_SCHEMA["required"]) == set(intent_extraction_agent._LLM_FIELDS)
    assert set(intent_extraction_agent._INTENT_SCHEMA["properties"]) == set(intent_extraction_agent._LLM_FIELDS)
    assert mock_chat.await_args.kwargs["options"] == {"temperature": 0, "num_predict": 256}


@pytest.mark.asyncio
async def test_extract_query_intent_rejects_invalid_model_response(monkeypatch):
    mock_chat = AsyncMock(return_value='{"category":"tiaras"}')
    monkeypatch.setattr(intent_extraction_agent, "chat", mock_chat)

    with pytest.raises(ValidationError):
        await intent_extraction_agent.extract_query_intent("Find a tiara", use_llm=True)


@pytest.mark.asyncio
async def test_llm_is_not_called_by_default(monkeypatch):
    mock_chat = AsyncMock()
    monkeypatch.setattr(intent_extraction_agent, "chat", mock_chat)
    monkeypatch.setattr(intent_extraction_agent.settings, "llm_intent_extraction", False)

    result = await intent_extraction_agent.extract_query_intent("22k gold bangles")

    assert result == QueryIntent(category="Bangles", metal="Gold", metal_purity="22K")
    mock_chat.assert_not_awaited()


@pytest.mark.asyncio
async def test_llm_values_never_override_rules_and_are_grounded(monkeypatch):
    # The LLM contradicts the rules (Rings) and invents a price and gender.
    response = '{"category":"Rings","target_gender":"Men","max_price":999,"occasion":["Bridal Wear"]}'
    monkeypatch.setattr(intent_extraction_agent, "chat", AsyncMock(return_value=response))

    result = await intent_extraction_agent.extract_query_intent(
        "bridal earrings", use_llm=True
    )

    assert result == QueryIntent(category="Earrings", occasion=["Bridal Wear"])


@pytest.mark.parametrize(
    "query, expected",
    [
        ("Tell me more about the Delicate Charms Bracelet .", {"category": "Bracelets"}),
        ("gold rings for women under 50000", {"category": "Rings", "target_gender": "Women", "metal": "Gold", "max_price": 50000}),
        ("something for my wife's anniversary under 2 lakh", {"target_gender": "Women", "max_price": 200000}),
        ("9k gold bracelet below 25K", {"category": "Bracelets", "metal": "Gold", "metal_purity": "9K", "max_price": 25000}),
        ("gold ring under 22k", {"category": "Rings", "metal": "Gold", "max_price": 22000}),
        ("bracelets between 5k and 20k", {"category": "Bracelets", "min_price": 5000, "max_price": 20000}),
        ("rings from 10000 upwards", {"category": "Rings", "min_price": 10000}),
        ("earrings 20,000 - 40,000", {"category": "Earrings", "min_price": 20000, "max_price": 40000}),
        ("diamond earrings around 1L", {"category": "Earrings", "gemstones": ["Diamond"], "min_price": 80000, "max_price": 120000}),
        ("18 karat diamond pendant above 1 lakh", {"category": "Pendants", "metal_purity": "18K", "gemstones": ["Diamond"], "min_price": 100000}),
        ("necklace without diamonds", {"category": "Necklaces", "exclude_gemstones": ["Diamond"]}),
        ("couple rings for him and her", {"category": "Rings"}),
        ("earrings and necklace set", {"categories": ["Earrings", "Necklaces"]}),
        ("rings for 2 and 3 year olds", {"category": "Rings", "target_gender": "Kids"}),
        ("show me jewelry", {}),
    ],
)
def test_rule_intent_extraction(query, expected):
    assert intent_extraction_agent.extract_rule_intent(query) == QueryIntent(**expected)
