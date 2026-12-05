"""Decide how to answer a chat message before any search or model call.

Rules only, so routing is instant. Follow-ups use the context the page sends back: the
pieces it shows, the filters behind them and the piece last opened.
"""

import re
from dataclasses import dataclass, field

from app.agents.intent_extraction_agent import extract_rule_intent
from app.constants import chat_patterns as pat
from app.constants.faq import FAQ
from app.constants.intent_patterns import UNAVAILABLE_METALS
from app.core.config import settings
from app.schemas.chat import ChatContext
from app.schemas.query_intent import QueryIntent
from app.services.catalog_overview import is_catalog_overview_request
from app.services.small_talk import normalize, small_talk_reply

WHICH_ONE_REPLY = (
    "Which piece do you mean? You can say \"the second one\" or open a piece and ask me about it."
)
_ORDINAL = re.compile(pat.ORDINAL_REFERENCE)
_THIS_PIECE = re.compile(pat.THIS_PIECE)
_COMPARE = re.compile(pat.COMPARE_PATTERN)
_SIMILAR = re.compile(pat.SIMILAR_PATTERN)
_MATCHING_SET = re.compile(pat.MATCHING_SET_PATTERN)
_MORE = re.compile(pat.MORE_PATTERN)
_QUESTION = re.compile(pat.QUESTION_CUE)
_SHOPPING = re.compile(pat.SHOPPING_CUE)
_JEWELLERY_WORDS = re.compile(rf"\b(?:{pat.JEWELLERY_WORDS})\b")
_POLICY = re.compile(rf"\b(?:{pat.POLICY_PATTERN})\b")
_DECLINE = re.compile(pat.META_PATTERNS["decline"])


@dataclass
class Route:
    """How to answer: ``kind`` names the handler in chat_service."""

    kind: str
    intent: QueryIntent = field(default_factory=QueryIntent)
    reply: str | None = None
    product_ids: list[str] = field(default_factory=list)
    # Spec questions about a piece, keys of DETAIL_FIELDS
    fields: list[str] = field(default_factory=list)
    refine: str | None = None
    # A store-policy note to add to a product answer
    note: str | None = None


def _found(pattern: str, text: str) -> bool:
    return bool(re.search(rf"\b(?:{pattern})\b", text))


def _first(options: dict[str, str], text: str) -> str | None:
    return next((name for name, pattern in options.items() if _found(pattern, text)), None)


def policy_reply(text: str) -> str:
    topic = next((label for pattern, label in pat.POLICY_TOPICS.items() if re.search(pattern, text)), "that")
    contact = f" at {settings.store_contact}" if settings.store_contact else ""
    return pat.POLICY_REPLY.format(topic=topic, contact=contact)


def referenced(text: str, shown: list[str]) -> list[str]:
    """Shown products a message points at by position, in the order named."""
    ids = []
    for match in _ORDINAL.finditer(text):
        *words, number = match.groups()
        word = next((w for w in words if w), None)
        index = pat.ORDINAL_WORDS[word] if word else int(number) - 1
        if -len(shown) <= index < len(shown) and shown[index] not in ids:
            ids.append(shown[index])
    return ids


def _faq(text: str, message: str) -> str | None:
    if not (_QUESTION.search(text) or message.rstrip().endswith("?")) or _SHOPPING.search(text):
        return None
    return next((answer for pattern, answer in FAQ.values() if re.search(pattern, text)), None)


def _piece_route(text: str, refs: list[str], context: ChatContext) -> Route | None:
    """Follow-ups about pieces already shown: more, similar, compare, details, refinements."""
    shown = context.shown_ids
    if shown and _MORE.fullmatch(text):
        return Route("more")
    about_this = bool(_THIS_PIECE.search(text))
    focus = refs[:1] or ([context.focus_id] if context.focus_id else []) or (shown[:1] if len(shown) == 1 else [])

    if _MATCHING_SET.search(text) and (refs or about_this or bool(focus)):
        return Route("matching_set", product_ids=focus) if focus else Route("canned", reply=WHICH_ONE_REPLY)
    if _SIMILAR.search(text) and (refs or about_this or bool(focus)):
        return Route("similar", product_ids=focus) if focus else Route("canned", reply=WHICH_ONE_REPLY)
    if _COMPARE.search(text) and shown:
        ids = refs if len(refs) >= 2 else list(dict.fromkeys([*refs, *([context.focus_id] if context.focus_id else []), *shown]))
        return Route("compare", product_ids=ids[:2])
    if refs or about_this:
        if not focus:
            return Route("canned", reply=WHICH_ONE_REPLY)
        return Route("detail", product_ids=focus, fields=[name for name, p in pat.DETAIL_FIELDS.items() if _found(p, text)])
    if shown and (refine := _first(pat.REFINEMENTS, text)):
        return Route("refine", refine=refine)
    return None


def route(message: str, context: ChatContext | None = None) -> Route:
    context = context or ChatContext()
    if (reply := small_talk_reply(message)) is not None:
        return Route("canned", reply=reply)

    text = normalize(message)
    intent = extract_rule_intent(message)
    # Every piece is gold, so "gold" alone narrows nothing
    filtered = intent.model_copy(update={"metal": None}).has_filters() or bool(intent.sort)

    if _POLICY.search(text):
        if not filtered:
            return Route("canned", reply=policy_reply(text))
        return Route("search", intent=intent, note=policy_reply(text))
    # Pointing at a piece by position beats a general answer; "is it ..." does not
    refs = referenced(message.casefold(), context.shown_ids)
    faq = _faq(text, message)
    if (context.shown_ids or context.focus_id) and (refs or not faq):
        if piece := _piece_route(text, refs, context):
            piece.intent = intent
            return piece
    if faq:
        return Route("canned", reply=faq)
    if _found(pat.META_PATTERNS["creative"], text):
        return Route("canned", reply=pat.META_REPLIES["creative"])

    if not filtered and not _JEWELLERY_WORDS.search(text):
        if _DECLINE.fullmatch(text):
            return Route("canned", reply=pat.META_REPLIES["decline"])
        for kind in ("identity", "off_topic"):
            if _found(pat.META_PATTERNS[kind], text):
                return Route("canned", reply=pat.META_REPLIES[kind])

    if not filtered and is_catalog_overview_request(message):
        return Route("overview")
    # A piece the catalog lacks, or a metal it lacks with nothing else to search for
    missing_piece = set(intent.unavailable) - set(UNAVAILABLE_METALS)
    if (missing_piece and not (intent.category or intent.categories)) or (intent.unavailable and not filtered):
        return Route("unavailable", intent=intent)
    is_question = bool(_QUESTION.search(text)) or message.rstrip().endswith("?")
    if is_question and not filtered and not _SHOPPING.search(text):
        return Route("ask", intent=intent)
    return Route("search", intent=intent)
