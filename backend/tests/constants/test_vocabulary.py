"""Tests for turning word lists into patterns."""

import re

import pytest

from app.constants.vocabulary import words_pattern


def matches(words, text):
    return [m.group(0) for m in re.finditer(rf"\b(?:{words_pattern(words)})\b", text)]


@pytest.mark.parametrize("text", ["earring", "ear ring", "ear-ring", "earrings", "ear  rings"])
def test_spaces_hyphens_and_plurals(text):
    assert matches(["ear ring"], text) == [text]


def test_whole_words_only():
    assert matches(["ring"], "earring") == []


def test_longest_phrase_wins():
    assert matches(["watch", "watch band"], "a watch band") == ["watch band"]


def test_regex_characters_are_literal():
    assert matches(["c.z"], "cz") == []


def test_exact_words_take_no_plural():
    assert matches(["bride"], "brides") == ["brides"]
    assert re.fullmatch(words_pattern(["bride"], plurals=False), "brides") is None
