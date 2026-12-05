from app.agents.sales_agent import _messages


def _product(name: str) -> dict:
    return {"name": name, "category": "Necklaces", "price": 45000}


def _prompt(*args, **kwargs) -> str:
    return _messages(*args, **kwargs)[-1]["content"]


def test_first_result_is_marked_best_match():
    prompt = _prompt("gold necklace for a wedding", [_product("Temple Haar"), _product("Chic Chain"), _product("Coin Mala")])
    assert "1. [Best match] Temple Haar" in prompt
    assert "2. Chic Chain" in prompt
    assert "Recommend product 1 first" in prompt


def test_named_products_are_not_marked_best_match():
    prompt = _prompt("tell me about the Chic Chain", [_product("Chic Chain"), _product("Temple Haar")], named_count=1)
    assert "[Best match]" not in prompt
