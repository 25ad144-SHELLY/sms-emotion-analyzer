"""The V2 and V3 models: a linear SVM over words, word pairs and sequences of 3 to 5 characters.

One message has up to hundreds of matching character sequences, which nobody could read as an explanation. So the effect
of every feature is shared among the words it covers:

- a word pair counts half for each of its words;
- a character sequence is split by how many of its characters lie in each word;
- a feature found several times is divided equally among the places.

This split is a choice, but nothing is lost: intercept + all words = the model's score, for every emotion.
"""

from __future__ import annotations

import html
import re
from collections import Counter
from collections.abc import Sequence
from typing import Any

import numpy as np
from scipy.sparse import hstack

from backend.app.highlight import message_parts
from backend.app.text import plain_apostrophes
from backend.app.uncertainty import has_negation, is_negated_everywhere
from ml.preprocessing.preprocess import LITERAL_HTML_TAG_RE, LITERAL_URL_RE, clean_text

WORD = re.compile(r"\w+(?:'\w+)*")
_SPACES = re.compile(r"\s+")


def tidy(text: str) -> str:
    """Remove what is not language. Unlike V1's ``clean_text`` this keeps contractions, because V2 was trained with them."""
    text = html.unescape(plain_apostrophes(text))
    text = LITERAL_URL_RE.sub(" ", LITERAL_HTML_TAG_RE.sub(" ", text))
    return _SPACES.sub(" ", text).strip()


class _Words:
    """Lets ``message_parts`` split text into the same words as the explanation."""

    build_tokenizer = staticmethod(lambda: WORD.findall)
    build_preprocessor = staticmethod(lambda: str.lower)
    get_stop_words = staticmethod(lambda: None)


class WordAndCharacterModel:
    def __init__(self, extractor: Any, classifier: Any, name: str, emotions: Sequence[str]) -> None:
        """``emotions`` are the names of the classes 0, 1, 2 and so on."""
        self.classifier, self.name, self.emotions = classifier, name, list(emotions)
        parts = dict(extractor.transformer_list)
        if list(parts) != ["word", "char"] or extractor.transformer_weights:
            raise ValueError("The feature extractor does not have the expected parts.")
        # Used one by one: together they would start scikit-learn's parallel machinery for every message.
        self._parts = list(parts.values())
        self._words, self._chars = parts["word"].vocabulary_, parts["char"].vocabulary_
        self._tokens = re.compile(parts["word"].token_pattern)
        self._lengths = range(parts["char"].ngram_range[0], parts["char"].ngram_range[1] + 1)
        self.features = len(self._words) + len(self._chars)
        if ([int(c) for c in classifier.classes_] != list(range(len(self.emotions)))
                or classifier.coef_.shape != (len(self.emotions), self.features)
                or parts["word"].ngram_range != (1, 2)
                or not all(re.search(r"\w", c) for c in self._chars)):  # each sequence must belong to some word
            raise ValueError("The model does not have the expected emotions and features.")

    def _places(self, text: str) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray]:
        """Find the features again in ``text``. Returns the words, and for each find: feature, word number and share."""
        words: dict[str, int] = {}
        owner = [-1] * len(text)
        for match in WORD.finditer(text):
            number = words.setdefault(match.group(), len(words))
            owner[match.start():match.end()] = [number] * len(match.group())
        found: list[tuple[int, int, float]] = []

        tokens = [(m.group(), owner[m.start()]) for m in self._tokens.finditer(text)]
        for token, word in tokens:
            if (feature := self._words.get(token)) is not None:
                found.append((feature, word, 1.0))
        for (a, first), (b, second) in zip(tokens, tokens[1:]):
            if (feature := self._words.get(f"{a} {b}")) is not None:
                found += [(feature, first, 0.5), (feature, second, 0.5)]

        for length in self._lengths:
            for start in range(len(text) - length + 1):
                if (feature := self._chars.get(text[start:start + length])) is not None:
                    covered = Counter(w for w in owner[start:start + length] if w >= 0)
                    size = covered.total()
                    found += [(len(self._words) + feature, word, n / size) for word, n in covered.items()]
        features, numbers, shares = zip(*found, strict=True) if found else ((), (), ())
        return list(words), np.array(features, dtype=int), np.array(numbers, dtype=int), np.array(shares, dtype=float)

    def explain(self, text: str, every_word: bool = True) -> dict[str, Any]:
        """Without ``every_word``, the slow sharing among words is skipped when the prediction does not depend on it."""
        model_input = tidy(text)
        lower = model_input.lower()
        row = hstack([part.transform([model_input]) for part in self._parts], format="csr")
        row.sort_indices()
        coef = self.classifier.coef_
        scores = self.classifier.intercept_ + (coef[:, row.indices] * row.data).sum(axis=1)
        order = np.argsort(-scores)
        win, second = int(order[0]), int(order[1])

        winner = self.emotions[win]
        # The negation rule was written for V1's cleaned text, where "can't" is "cannot".
        cleaned = clean_text(plain_apostrophes(text))[0]
        terms = self._terms(lower, row, win, second) if every_word or has_negation(cleaned) else []
        deciding = max(terms, key=lambda t: t["contribution"][winner])["term"] if terms else ""
        return {
            "model_input": model_input,
            "predicted": winner,
            "runner_up": self.emotions[second],
            "margin": float(scores[win] - scores[second]),
            "scores": {e: float(scores[k]) for k, e in enumerate(self.emotions)},
            "intercepts": {e: float(self.classifier.intercept_[k]) for k, e in enumerate(self.emotions)},
            "terms": terms,
            "unknown_tokens": [t for t in self._tokens.findall(lower) if t not in self._words],
            # Character sequences match almost anything, even "asdfgh", so only whole words count as known.
            "knows_a_word": bool((row.indices < len(self._words)).any()),
            "negated": is_negated_everywhere(deciding, cleaned),
        }

    def _terms(self, lower: str, row: Any, win: int, second: int) -> list[dict[str, Any]]:
        """Each word's share of the score, ordered by effect on the winner compared with the runner-up."""
        coef = self.classifier.coef_
        words, features, numbers, shares = self._places(lower)
        column = np.searchsorted(row.indices, features)
        weights = shares / np.bincount(column, shares, minlength=row.nnz)[column] * row.data[column]
        weight = np.bincount(numbers, weights, minlength=len(words))
        effect = np.array([np.bincount(numbers, weights * coef[k, features], minlength=len(words))
                           for k in range(len(self.emotions))])
        ranked = [int(j) for j in np.argsort(-np.abs(effect[win] - effect[second]), kind="stable") if weight[j] > 0]
        return [{"term": words[j], "tfidf": float(weight[j]),
                 "contribution": {e: float(effect[k, j]) for k, e in enumerate(self.emotions)}} for j in ranked]

    def message_parts(self, text: str, e: dict[str, Any]) -> list[dict[str, Any]]:
        return message_parts(text, e["model_input"], {t["term"] for t in e["terms"]}, _Words, clean=tidy)
