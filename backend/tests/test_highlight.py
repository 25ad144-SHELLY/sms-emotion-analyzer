"""Tracing the model's terms back to the typed message. All messages are made up."""

from __future__ import annotations

import pytest


def parts(service, message):
    return service.explain(message, None)["message_parts"]


def used(service, message):
    return {p["text"]: p["terms"] for p in parts(service, message) if p["terms"]}


@pytest.mark.parametrize("message", [
    "I'm nervous but excited 😭 about tomorrow", "I didn’t sleep, didnt eat", "<b>So happy</b> &amp; loved https://x.com/happy now",
    "don&rsquo;t be sad", "i don t feel sad", "  HAPPY!!!\n\n", "😭😭", "नमस्ते happy", "I <really love> you", "happy sad " * 200,
])
def test_parts_rebuild_the_message_and_cover_every_term(service, message):
    r = service.explain(message, None)
    assert "".join(p["text"] for p in r["message_parts"]) == message
    assert {t for p in r["message_parts"] for t in p["terms"]} == {t["term"] for t in r["terms"]}


def test_words_and_phrases_are_traced(service):
    assert used(service, "I feel NERVOUS!") == {"feel": ["feel", "feel nervous"], "NERVOUS": ["feel nervous", "nervous"]}


def test_changed_words_point_to_what_was_typed(service):
    assert "did" in used(service, "I didn’t sleep")["didn’t"]
    assert used(service, "see https://example.com/happy")["https://example.com/happy"] == ["<url>"]


def test_only_real_uses_are_marked(service):
    # "happy" inside the address was never read as a word.
    assert list(used(service, "https://x.com/happy happy")) == ["https://x.com/happy", "happy"]
    assert used(service, "asdfgh qwerty") == {}


def test_parts_do_not_depend_on_top_n(service):
    message = "I feel nervous but excited about tomorrow"
    assert service.explain(message, 1)["message_parts"] == parts(service, message)
