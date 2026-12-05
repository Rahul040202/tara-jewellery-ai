from app.models.product import Product
from app.services.visual_rerank import agreement, query_attributes, rerank


def piece(product_id, **values) -> Product:
    return Product(product_id=product_id, **values)


def test_agreement():
    assert agreement({"rose"}, {"rose", "white"}) == 1
    assert agreement({"rose"}, {"yellow"}) == -1
    assert agreement(set(), {"yellow"}) == 0
    assert agreement({"rose"}, set()) == 0


def test_matching_metal_and_look_move_ahead_of_a_slightly_closer_match():
    query = query_attributes(["yellow"], [], "traditional")
    matches = [
        (piece("modern-rose", metal_colours=["rose"], look="modern"), 0.82),
        (piece("temple-yellow", metal_colours=["yellow"], look="traditional"), 0.80),
    ]
    assert [p.product_id for p, _ in rerank(matches, query)] == ["temple-yellow", "modern-rose"]


def test_pink_stones_match_a_red_query_and_plain_pieces_clash():
    query = query_attributes([], ["red"])
    matches = [
        (piece("plain", gemstones=[]), 0.85),
        (piece("pink", gemstones=["Stone"], stone_colours=["pink"]), 0.83),
    ]
    assert [p.product_id for p, _ in rerank(matches, query)] == ["pink", "plain"]


def test_unknown_attributes_keep_similarity_order():
    matches = [(piece("a"), 0.9), (piece("b"), 0.8)]
    assert [p.product_id for p, _ in rerank(matches, query_attributes())] == ["a", "b"]


def test_similarity_is_not_changed():
    matches = [(piece("a", metal_colours=["rose"]), 0.7)]
    assert rerank(matches, query_attributes(["rose"]))[0][1] == 0.7
