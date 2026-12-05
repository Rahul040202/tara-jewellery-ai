"""Routing and filters for a set of everyday chat messages (tests/data/chat_queries.json).

Each case names the route and, optionally, filters the message must produce. "_ids",
"_fields" and "_refine" check the follow-up details instead of filters. Context "shown"
means five pieces are on screen (p1..p5); "focus" names the piece last opened.
"""

import json
from pathlib import Path

import pytest

from app.domain.chat_context import ChatContext
from app.domain.routing import route

CASES = json.loads((Path(__file__).parents[1] / "data" / "chat_queries.json").read_text(encoding="utf-8"))
SHOWN = ["p1", "p2", "p3", "p4", "p5"]


def _context(spec: dict | None) -> ChatContext | None:
    if not spec:
        return None
    return ChatContext(shown_ids=SHOWN if spec.get("shown") else [], focus_id=spec.get("focus"))


@pytest.mark.parametrize("case", CASES, ids=[case["message"] for case in CASES])
def test_chat_query(case):
    decision = route(case["message"], _context(case.get("context")))

    assert decision.kind == case["route"]
    for field, expected in (case.get("expect") or {}).items():
        if field == "_ids":
            assert decision.product_ids == expected
        elif field == "_fields":
            assert decision.fields == expected
        elif field == "_refine":
            assert decision.refine == expected
        else:
            assert getattr(decision.intent, field) == expected, field
