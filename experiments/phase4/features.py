"""Phase 4 text features: negation marking and a fixed emoji map. Nothing here is learned."""

from __future__ import annotations

import re

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from ml.evaluation.error_analysis import NEGATION_RE, NEGATION_WINDOW, NEGATION_WORDS

STOP_KEEP_NEGATION = sorted(ENGLISH_STOP_WORDS - set(NEGATION_WORDS))
_TOKEN = re.compile(r"<url>|\w+|[^\w\s]", re.IGNORECASE)


def mark_negation(text: str) -> str:
    """``i am not very happy`` -> ``i am not very happy_neg``. Punctuation and 'but' end the scope."""
    out, left = [], 0
    for tok in _TOKEN.findall(text):
        if NEGATION_RE.fullmatch(tok):
            left = NEGATION_WINDOW
            out.append(tok)
            continue
        if tok.lower() == "but" or not re.match(r"\w|<url>", tok, re.IGNORECASE):
            left = 0
        if left and tok.lower() not in ENGLISH_STOP_WORDS and re.match(r"\w", tok):
            out.append(tok + "_neg")
        else:
            out.append(tok)
        left = max(0, left - 1)
    return " ".join(out)


# Emoji -> a plain word with the same usual meaning. Chosen by meaning, not by model score.
EMOJI_WORDS: dict[str, str] = {
    **dict.fromkeys("😀😃😄😁😊🙂☺😺🥳🎉🎊", "happy"), **dict.fromkeys("😆🤣", "amused"),
    **dict.fromkeys("🤩", "excited"), **dict.fromkeys("😌", "relaxed"), **dict.fromkeys("😎", "confident"),
    **dict.fromkeys("❤♥💕💖💗💓💞💘💝💙💚💛💜🧡🥰😍😘😻🤗", "loving"),
    **dict.fromkeys("😢😞😔🙁☹😟😿😥", "sad"), **dict.fromkeys("💔", "heartbroken"),
    **dict.fromkeys("😩😫", "exhausted"),
    **dict.fromkeys("😠😡🤬👿💢", "angry"), **dict.fromkeys("😤😒🙄", "annoyed"),
    **dict.fromkeys("😨😱", "terrified"), **dict.fromkeys("😰😧", "anxious"),
    **dict.fromkeys("😲😮😯🤯", "shocked"),
}
# Common emoji whose emotion depends on context. They add no word; they mark the message uncertain.
AMBIGUOUS_EMOJI = frozenset("😭😂😅🙃😏😳🙏😬🥺🥲💀😐😑🤔🔥")
EMOTICON_WORDS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?<!\w)[:;=]['’]-?\(+"), "sad"),
    (re.compile(r"(?<!\w)[:=]-?\(+"), "sad"),
    (re.compile(r"(?<!\w)[:=]-?[)D]+(?!\w)"), "happy"),
    (re.compile(r"(?<![\w<])<3+(?!\d)"), "loving"),
]
_MODIFIERS = re.compile("[\ufe0e\ufe0f\u200d\U0001F3FB-\U0001F3FF]")
_PICTOGRAPH = re.compile("[\u2600-\u27bf\U0001F300-\U0001FAFF\u2665]")


def map_emoji(text: str) -> tuple[str, list[str]]:
    """Return ``(text with emoji replaced by words, emoji with no reliable meaning)``."""
    uncertain: list[str] = []
    text = _MODIFIERS.sub("", text)
    for pattern, word in EMOTICON_WORDS:
        text = pattern.sub(f" {word} ", text)

    def swap(m: re.Match[str]) -> str:
        if m.group() in EMOJI_WORDS:
            return f" {EMOJI_WORDS[m.group()]} "
        uncertain.append(m.group())
        return " "

    return re.sub(r"\s+", " ", _PICTOGRAPH.sub(swap, text)).strip(), uncertain
