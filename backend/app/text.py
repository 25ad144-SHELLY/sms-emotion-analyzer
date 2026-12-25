"""Prepares phone text for the frozen Phase 1 cleaning, which only knows the plain apostrophe."""

from __future__ import annotations

import re

# Curly and similar marks, or their HTML codes, between two letters. Quotation marks around words stay as they are.
_APOSTROPHE = re.compile(
    r"(?<=[^\W\d_])(?:[\u2019\u2018\u02BC\uFF07]|&(?:rsquo|lsquo|#8217|#8216|#x2019|#x2018);)(?=[^\W\d_])", re.IGNORECASE)


def plain_apostrophes(text: str) -> str:
    """``don’t`` -> ``don't``."""
    return _APOSTROPHE.sub("'", text)
