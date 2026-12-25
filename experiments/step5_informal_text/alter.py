"""Alters labelled rows in ways that keep their meaning. Imports no repair rule except for the circular 'listed' case."""

from __future__ import annotations

import re

import numpy as np

_WORD = re.compile(r"(?<![<\w])[a-z]+(?![>\w])")
VOWELS = "aeiou"


def swap(text: str, word: str, new: str) -> str:
    return re.sub(rf"(?<![<\w]){re.escape(word)}(?![>\w])", new, text)


def content_words(text: str, stop: frozenset[str], least: int = 3) -> list[str]:
    return [w for w in dict.fromkeys(_WORD.findall(text)) if w not in stop and len(w) >= least]


def stretch(word: str, extra: int, rng: np.random.Generator) -> str:
    draw, vowels = rng.random(), [i for i, c in enumerate(word) if c in VOWELS]
    at = len(word) - 1 if draw < 0.5 else int(rng.choice(vowels)) if draw < 0.8 and vowels else int(rng.integers(len(word)))
    return word[:at] + word[at] * (extra + 1) + word[at + 1:]


def drop_g(text: str, stop: frozenset[str]) -> str:
    for w in content_words(text, stop, 5):
        if w.endswith("ing"):
            text = swap(text, w, w[:-1])
    return text


def drop_vowels(word: str) -> str:
    return word[0] + re.sub("[aeiou]", "", word[1:])


ABBREVIATIONS = {"love": "luv", "great": "gr8", "thanks": "thx", "awesome": "awsum", "sorry": "sry", "excited": "hyped", "favorite": "fav",
                 "good": "gud", "tonight": "2nite", "tomorrow": "2moro", "birthday": "bday", "exhausted": "knackered",
                 "please": "plz", "today": "2day", "weekend": "wknd", "seriously": "srsly", "night": "nite", "later": "l8r"}


def abbreviate(text: str) -> str:
    for word, short in ABBREVIATIONS.items():
        text = swap(text, word, short)
    return text
