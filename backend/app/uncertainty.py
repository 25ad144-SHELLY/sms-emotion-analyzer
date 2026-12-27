"""Finds negated words, so that answers resting on them are not called confident.

The model cannot read negation. Nothing here makes it understand "not happy": it only spots that the answer
depends on a negated word. The scope rule follows NegEx (Chapman et al., 2001). See experiments/step2_uncertainty.
"""

from __future__ import annotations

import re
from typing import Any

SCOPE_WORDS = 3  # The Phase 4 window. NegEx's 5 warned on too many training messages.
HIDDEN = "hiddenword"  # not in the model's vocabulary, so the model ignores it

_TOKEN = re.compile(r"<URL>|\w+(?:'\w+)*|[^\w\s]", re.IGNORECASE)
_CUE = re.compile(
    r"not|no|never|cannot|nor|neither|none|nothing|nobody|nowhere|without|hardly|barely|scarcely|rarely|seldom"
    r"|aint|(?:must|need|might|shan|dare)nt|\w+n't", re.IGNORECASE)
_END = re.compile(r"but|however|though|although|yet|still|except|because|since|[.!?;:,()\u2026\n-]", re.IGNORECASE)
# Phrases with a negation word that negate nothing after them. Matched on the cleaned text, where "can't" is "cannot".
_PSEUDO = re.compile(
    r"\b(?:not (?:only|just|to mention)|no (?:doubt|wonder|problem|worries|way)|why not"
    r"|cannot (?:wait|stop|help)|could not (?:stop|help)"
    r"|(?:never|not) (?:been|felt|had) (?:so|more|this|such|better|\w+ier)|could not (?:be|feel) (?:more|better|\w+ier))\b",
    re.IGNORECASE)


def hide_negated(text: str, scope: int = SCOPE_WORDS) -> str:
    """Replace the words in the scope of a negation: ``I am not happy, just tired`` -> ``I am not hiddenword , just tired``."""
    pseudo = [m.span() for m in _PSEUDO.finditer(text)]
    tokens = list(_TOKEN.finditer(text))
    out, left = [], 0
    for i, token in enumerate(tokens):
        word = token.group()
        following = tokens[i + 1].group().lower() if i + 1 < len(tokens) else ""
        if _END.fullmatch(word) or (word.lower() == "and" and following in {"i", "we", "you", "he", "she", "it", "they"}):
            left = 0
        elif _CUE.fullmatch(word):
            left = 0 if any(a <= token.start() < b for a, b in pseudo) else scope
        elif left:
            left -= 1
            word = HIDDEN
        out.append(word)
    return " ".join(out)


def has_negation(text: str) -> bool:
    return HIDDEN in hide_negated(text)


def is_negated_everywhere(word: str, text: str) -> bool:
    """True if ``word`` is in the cleaned ``text``, but only in the scope of a negation."""
    def words(s: str) -> set[str]:
        return {t.lower() for t in _TOKEN.findall(s)}
    return word in words(text) and word not in words(hide_negated(text))


def rests_on_negated_word(explanation: dict[str, Any], vectorizer: Any) -> bool:
    """True if the word that did most for the answer is negated everywhere it appears."""
    text = hide_negated(explanation["model_input"])
    if HIDDEN not in text or not explanation["terms"]:
        return False
    winner = explanation["predicted"]
    deciding = max(explanation["terms"], key=lambda t: t["contribution"][winner])["term"]
    return vectorizer.vocabulary_[deciding] not in vectorizer.transform([text]).indices
