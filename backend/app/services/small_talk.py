"""Canned replies for greetings and other small talk."""

import re

_FILLER = r"(?:there|tara|team|all|everyone|again|so\s+much|a\s+lot|very\s+much|dear|friend|bot|assistant|please|pls|and|so|oh|ah)"
_INTENTS: dict[str, str] = {
    "bye": r"bye+|goodbye|good\s*bye|see\s+(?:you|ya)(?:\s+later)?|good\s*night|take\s+care|cya|ttyl",
    "thanks": r"thanks?|thank\s+(?:you|u)|thx|ty|thankyou|much\s+appreciated|appreciate\s+it",
    "help": r"who\s+are\s+you|what\s+are\s+you|what\s+can\s+you\s+do|what\s+do\s+you\s+do|"
    r"how\s+(?:does\s+this|do\s+you)\s+work|help(?:\s+me)?|can\s+you\s+help(?:\s+me)?",
    "how_are_you": r"how\s+are\s+(?:you|u)(?:\s+doing)?(?:\s+today)?|how\s+r\s+u|how'?s\s+it\s+going|"
    r"what'?s\s+up|wh?at\s+up|sup",
    "greeting": r"h+i+|h+e+l+o+|hey+|heya|hiya|howdy|yo|namaste|namaskar|hola|greetings|"
    r"good\s+(?:morning|afternoon|evening|day)|gm",
    "ack": r"ok(?:ay)?|k|cool|great|nice|awesome|perfect|alright|got\s+it|sure|fine|wow|lovely|amazing",
}
_ANY = "|".join(f"(?:{pattern})" for pattern in _INTENTS.values())
_SMALL_TALK = re.compile(rf"^(?:(?:{_ANY}|{_FILLER})(?:\s+|$))+$")
_PRIORITY = ("bye", "thanks", "help", "how_are_you", "greeting", "ack")

_REPLIES = {
    "greeting": (
        "Hello! I'm here to help you find the perfect piece of jewellery. "
        "Tell me what you're looking for, like rings, earrings, necklaces, pendants, "
        "bracelets or bangles, or share an occasion or budget and I'll pull up some options."
    ),
    "how_are_you": (
        "I'm doing well, thank you for asking! What can I help you find today? "
        "You can ask for a type of jewellery, a gold purity, gemstones or a budget."
    ),
    "help": (
        "I'm your jewellery shopping assistant. I can search the catalogue by category, "
        "gold purity (9K to 22K), diamonds or other stones, who it's for, occasion and "
        "budget, and tell you more about any piece by name. Try something like "
        "\"diamond earrings under 50,000\" or \"22K gold bangles for a wedding\"."
    ),
    "thanks": (
        "You're welcome! Let me know if you'd like to see anything else, "
        "or ask me about any piece that caught your eye."
    ),
    "bye": "Thank you for visiting! Come back any time you'd like help finding something special.",
    "ack": "Great! What would you like to look at next? A category, an occasion or a budget is a good place to start.",
}


def normalize(message: str) -> str:
    """Lowercase, strip punctuation and collapse whitespace."""
    text = message.casefold().replace("’", "'")
    text = re.sub(r"[^\w\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def small_talk_reply(message: str) -> str | None:
    """The canned reply if the whole message is small talk, else None."""
    text = normalize(message)
    if not text or len(text) > 80 or not _SMALL_TALK.fullmatch(text):
        return None
    for intent in _PRIORITY:
        if re.search(rf"(?:^|\s)(?:{_INTENTS[intent]})(?:\s|$)", text):
            return _REPLIES[intent]
    return None
