"""Candidate rules for informal text. Each takes cleaned text and returns text; nothing here is learned."""

from __future__ import annotations

import itertools
import re
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "experiments" / "phase4"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from features import EMOJI_WORDS, map_emoji  # noqa: E402  (the frozen Phase 4 map)

_WORD = re.compile(r"(?<![<\w])[a-z0-9]+(?![>\w])", re.IGNORECASE)
_RUN3 = re.compile(r"([a-z])\1{2,}", re.IGNORECASE)
_RUN2 = re.compile(r"([a-z])\1+", re.IGNORECASE)

# Abbreviations with one usual meaning, written from general knowledge and not from any EMOTIS message.
SLANG: dict[str, str] = {
    **dict.fromkeys(("luv", "lov", "lurv"), "love"), **dict.fromkeys(("ily", "ilu"), "i love you"),
    "ilysm": "i love you so much", **dict.fromkeys(("xoxo", "xox"), "hugs kisses"),
    **dict.fromkeys(("omg", "omfg"), "oh my god"), "wtf": "what the fuck", "fml": "fuck my life", "smh": "shaking my head",
    **dict.fromkeys(("lmao", "rofl", "lolz"), "lol"), **dict.fromkeys(("plz", "pls"), "please"),
    **dict.fromkeys(("thx", "thnx", "thanx", "tnx", "ty"), "thanks"), "tysm": "thanks so much",
    "gr8": "great", **dict.fromkeys(("gd", "gud"), "good"), **dict.fromkeys(("awsum", "awsome"), "awesome"),
    "l8": "late", "l8r": "later", "m8": "mate", "b4": "before", "2day": "today",
    **dict.fromkeys(("2moro", "2mrw", "tmrw", "tmr", "tomoro"), "tomorrow"), **dict.fromkeys(("2nite", "tonite"), "tonight"),
    "nite": "night", "bday": "birthday", "wknd": "weekend", **dict.fromkeys(("congrats", "grats"), "congratulations"),
    **dict.fromkeys(("sry", "soz"), "sorry"), **dict.fromkeys(("fav", "fave"), "favorite"), "gf": "girlfriend", "bff": "best friend",
    "u": "you", "abt": "about", "msg": "message", "txt": "text", **dict.fromkeys(("wat", "wut", "wot"), "what"),
    "dat": "that", "dis": "this", "da": "the", "hav": "have", **dict.fromkeys(("bcuz", "bcz"), "because"),
    "srsly": "seriously", "tbh": "honestly", "ngl": "honestly", "rn": "right now", "af": "as fuck",
    **dict.fromkeys(("hyped", "psyched", "stoked"), "excited"), "gutted": "very disappointed", "knackered": "exhausted",
}


class Known:
    """Words the model can read, with how common they were in its training part."""

    def __init__(self, vectorizer: Any) -> None:
        idf = vectorizer.idf_
        self.idf = {t: idf[i] for t, i in vectorizer.vocabulary_.items() if " " not in t}
        self.idf |= dict.fromkeys(vectorizer.get_stop_words(), 0.0)  # the most common words of all

    def __contains__(self, word: str) -> bool:
        return word.lower() in self.idf


def st0(text: str, known: Known) -> str:
    return _WORD.sub(lambda m: _RUN3.sub(r"\1\1", m.group()), text)


def _shorten(word: str, known: Known, run: re.Pattern[str]) -> str:
    runs = list(run.finditer(word))
    if word in known or not runs or len(runs) > 6:
        return word
    options = []
    for sizes in itertools.product((1, 2), repeat=len(runs)):
        out, at = [], 0
        for m, size in zip(runs, sizes):
            out += [word[at:m.start()], m.group(1) * size]
            at = m.end()
        options.append("".join(out) + word[at:])
    found = [o for o in dict.fromkeys(options) if o in known]
    return min(found, key=lambda o: known.idf[o.lower()]) if found else word


def st1(text: str, known: Known) -> str:
    def fix(m: re.Match[str]) -> str:
        word = m.group()
        # Only runs of three or more are cut; ordinary double letters such as "pp" in "happyyy" stay.
        return _shorten(word, known, _RUN3)
    return _WORD.sub(fix, text)


def st2(text: str, known: Known) -> str:
    return _WORD.sub(lambda m: _shorten(m.group(), known, _RUN2), st1(text, known))


def sl1(text: str, known: Known) -> str:
    return _WORD.sub(lambda m: m.group() if m.group() in known else SLANG.get(m.group().lower(), m.group()), text)


def sl2(text: str, known: Known) -> str:
    def fix(m: re.Match[str]) -> str:
        w = m.group()
        return w + "g" if w.lower().endswith("in") and w not in known and w + "g" in known else w
    return _WORD.sub(fix, sl1(text, known))


def em1(text: str, known: Known) -> str:
    return map_emoji(text)[0]


RULES: dict[str, Callable[[str, Known], str]] = {"ST0": st0, "ST1": st1, "ST2": st2, "SL1": sl1, "SL2": sl2, "EM1": em1}

# The emotion each map word stands for, by meaning.
WORD_EMOTION = {"happy": "joy", "amused": "joy", "excited": "joy", "relaxed": "joy", "confident": "joy", "loving": "love",
                "sad": "sadness", "heartbroken": "sadness", "exhausted": "sadness", "angry": "anger", "annoyed": "anger",
                "terrified": "fear", "anxious": "fear", "shocked": "surprise"}
EMOJI_BY_EMOTION: dict[str, list[str]] = {}
for _e, _w in EMOJI_WORDS.items():
    EMOJI_BY_EMOTION.setdefault(WORD_EMOTION[_w], []).append(_e)


def emoji_emotions(text: str) -> set[str]:
    return {WORD_EMOTION[EMOJI_WORDS[c]] for c in text if c in EMOJI_WORDS}
