"""Canned replies for greetings and other small talk."""

import re

from app.constants.small_talk import (
    FILLER,
    INTENT_PATTERNS,
    MAX_MESSAGE_CHARS,
    PRIORITY,
    REPLIES,
)

_ANY = "|".join(f"(?:{pattern})" for pattern in INTENT_PATTERNS.values())
_SMALL_TALK = re.compile(rf"^(?:(?:{_ANY}|{FILLER})(?:\s+|$))+$")


def normalize(message: str) -> str:
    """Lowercase, strip punctuation and collapse whitespace."""
    text = message.casefold().replace("’", "'")
    text = re.sub(r"[^\w\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def small_talk_reply(message: str) -> str | None:
    """The canned reply if the whole message is small talk, else None."""
    text = normalize(message)
    if not text or len(text) > MAX_MESSAGE_CHARS or not _SMALL_TALK.fullmatch(text):
        return None
    for intent in PRIORITY:
        if re.search(rf"(?:^|\s)(?:{INTENT_PATTERNS[intent]})(?:\s|$)", text):
            return REPLIES[intent]
    return None
