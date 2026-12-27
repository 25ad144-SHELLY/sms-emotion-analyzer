"""Finds where the model's terms come from in the message as it was typed."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any

from backend.app.text import plain_apostrophes
from ml.preprocessing.preprocess import clean_text

# A piece of typed text that cleaning turns into zero or more whole words: a tag, a web address, or a word
# with any apostrophes or HTML codes inside it.
_PIECE = re.compile(
    r"</?[a-zA-Z][^>]*>|(?:https?://|www\.)\S+|&#?\w+;|\w+(?:(?:['\u2019\u2018\u02BC\uFF07]|&\#?\w+;)\w+)*", re.IGNORECASE)


def _clean(piece: str) -> str:
    return clean_text(plain_apostrophes(piece))[0]


def message_parts(text: str, model_input: str, terms: Collection[str], vectorizer: Any,
                  clean: Callable[[str], str] = _clean) -> list[dict[str, Any]]:
    """Split ``text`` into parts that join back into it exactly, each with the terms it belongs to.

    A word that cannot be traced with certainty gets no terms, so nothing is highlighted by guesswork.
    """
    split = vectorizer.build_tokenizer()
    lower = vectorizer.build_preprocessor()
    stop = vectorizer.get_stop_words() or frozenset()

    @lru_cache(maxsize=None)
    def words_in(piece: str) -> tuple[str, ...]:
        return tuple(split(lower(clean(piece))))

    pieces = list(_PIECE.finditer(text))
    typed = [(word, i) for i, piece in enumerate(pieces) for word in words_in(piece.group())]
    read = split(lower(model_input))
    if [word for word, _ in typed] == read:
        origin = {k: i for k, (_, i) in enumerate(typed)}
    else:
        blocks = SequenceMatcher(None, read, [word for word, _ in typed], autojunk=False).get_matching_blocks()
        origin = {b.a + n: typed[b.b + n][1] for b in blocks for n in range(b.size)}

    # The vectorizer drops stop words first and then pairs up the neighbours that remain.
    kept = [k for k, word in enumerate(read) if word not in stop]
    found: dict[int, list[str]] = {}
    for n, k in enumerate(kept):
        for used in ((k,), (k, *kept[n + 1:n + 2])):
            term = " ".join(read[u] for u in used)
            if term not in terms:
                continue
            for u in used:
                if u in origin and term not in found.setdefault(origin[u], []):
                    found[origin[u]].append(term)

    parts, end = [], 0
    for i, piece in enumerate(pieces):
        if not found.get(i):
            continue
        if piece.start() > end:
            parts.append({"text": text[end:piece.start()], "terms": []})
        parts.append({"text": piece.group(), "terms": found[i]})
        end = piece.end()
    if end < len(text):
        parts.append({"text": text[end:], "terms": []})
    return parts
