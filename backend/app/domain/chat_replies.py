"""Reply text the chat writes without a model."""

from app.constants.catalog import category_list
from app.constants.intent_patterns import UNAVAILABLE_METALS
from app.domain.catalog_overview import format_inr
from app.domain.product import Product

NOT_FOUND_REPLY = (
    "I couldn't find anything in the collection for that. Tell me what kind of piece you have in mind "
    f"({category_list('or')}), or a budget or occasion, "
    "and I'll pull up some options."
)
NO_MORE_REPLY = "That's everything I have that matches. Try a wider budget or another style and I'll look again."
PIECE_GONE_REPLY = "I couldn't find that piece any more. Could you pick one from the latest results?"
GENERAL_FALLBACK = (
    "I'm not sure about that one. I can help you find a piece, or answer questions about gold, diamonds, care and sizing."
)
COMPARE_NEEDS_TWO = "I need two pieces to compare. Try \"compare the first and the third\"."


def unavailable_reply(names: list[str]) -> str:
    metals = [name for name in names if name in UNAVAILABLE_METALS]
    items = [name for name in names if name not in UNAVAILABLE_METALS]
    sentences = []
    if metals:
        listed = " or ".join(m for m in metals if m != "other metals") or "other metals"
        sentence = f"The collection is all real gold, so there's no {listed} here"
        if {"silver", "platinum"} & set(metals):
            sentence += ", but white gold has a very similar look"
        sentences.append(sentence + ".")
    if items:
        listed = " or ".join(items)
        sentences.append(f"We don't carry {listed}; the collection has {category_list()}.")
    return " ".join(sentences)


def product_facts(product: Product, fields: list[str]) -> str:
    """Answers to spec questions, straight from the catalog record."""
    name = (product.name or "This piece").strip()
    gold = " and ".join(product.metal_colours)
    metal = " ".join(filter(None, [product.metal_purity, gold, (product.metal or "gold").lower()]))
    stones = product.stone_types or [g.lower() for g in product.gemstones]
    answers = {
        "price": f"it's priced at {format_inr(product.price)}" if product.price is not None else "I don't have its price",
        "weight": f"it weighs {product.weight_grams} g" if product.weight_grams is not None else "its weight isn't listed",
        "purity": f"it's made in {metal}" if product.metal_purity else "its purity isn't listed",
        "stones": f"it's set with {', '.join(stones)}" if stones else "no stones are listed for it",
        "metal_colour": f"it comes in {gold} gold" if gold else "its gold colour isn't listed",
        "size": f"its size is {product.size}" if product.size else "its size isn't listed; the store team can confirm it",
        "gender": f"it's listed for {product.target_gender.lower()}" if product.target_gender else "it isn't listed for anyone in particular",
    }
    chosen = [answers[field] for field in fields if field in answers] or [
        answers[field] for field in ("price", "purity", "stones", "weight")
    ]
    text = "; ".join(chosen)
    return f"**{name}**: {text[0].upper()}{text[1:]}."
