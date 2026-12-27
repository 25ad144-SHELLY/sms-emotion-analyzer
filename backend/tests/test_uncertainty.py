"""When an answer is called uncertain. The messages are made up, and passing says nothing about accuracy on real SMS."""

from __future__ import annotations

import pytest

from backend.app.text import plain_apostrophes
from backend.app.uncertainty import hide_negated

NEGATED = [
    "I am not happy about it", "I am no longer happy", "I never feel happy", "I cannot feel happy", "I don't feel happy",
    "I didn't feel happy", "She isn't happy", "I can't feel happy", "I couldn't feel happy", "I won't feel happy",
    "aint happy", "I ain't happy", "hardly happy", "nobody is happy",
]


@pytest.mark.parametrize("message", NEGATED)
def test_negated_messages_are_uncertain(either, message):
    r = either.predict(message)
    assert (r["status"], r["warnings"]) == ("uncertain", ["possible_negation"])
    assert "possible_negation" in r["uncertainty_reasons"]


@pytest.mark.parametrize("mark", ["\u2019", "\u2018", "\u02bc", "\uff07", "&rsquo;", "&#8217;"])
@pytest.mark.parametrize("message", ["I can't be happy", "I DON'T love this", "It isn't great", "I'm so angry, don't call"])
def test_phone_apostrophes_match_the_plain_one(either, message, mark):
    typed, plain = either.explain(message.replace("'", mark), None), either.explain(message, None)
    # The parts repeat the message as typed, so only their text may differ.
    typed_parts, plain_parts = typed.pop("message_parts"), plain.pop("message_parts")
    assert typed == plain
    assert [p["terms"] for p in typed_parts] == [p["terms"] for p in plain_parts]
    assert "".join(p["text"] for p in typed_parts) == message.replace("'", mark)


def test_only_apostrophes_inside_words_change():
    message = "\u2018happy\u2019 she said, \u201cok\u201d at 5\u2019 &rsquo; &amp;"
    assert plain_apostrophes(message) == message


@pytest.mark.parametrize("message", [
    "I'm happy", "I am so angry!", "I'm scared", "I feel so lonely tonight", "HAPPY!!!", "I was amazed by the news",
    "I am thrilled with my results", "I'm terrified of the exam", "I feel devastated",
])
def test_clear_emotions_are_confident(either, message):
    r = either.predict(message)
    assert (r["status"], r["uncertainty_reasons"], r["warnings"]) == ("confident", [], [])


@pytest.mark.parametrize("message", [
    "No, I am happy", "I can't wait, I'm so excited", "not only happy but thrilled", "No doubt I am terrified",
    "I did not sleep but I am so excited", "Not tired. I am happy", "I am not happy, now I am happy",
])
def test_a_negation_word_alone_causes_no_warning(either, message):
    r = either.predict(message)
    assert (r["status"], r["warnings"]) == ("confident", [])


@pytest.mark.parametrize("message", [
    "Okay.", "I will reach at 5 PM.", "Meeting postponed to tomorrow.", "Thank you.", "Noted.",
])
def test_neutral_messages_are_uncertain(either, message):
    assert either.predict(message)["status"] == "uncertain"


def test_v1_on_messages_that_v2_answers_differently(service_v1):
    assert service_v1.predict("I couldn't be happier")["status"] == "confident"
    assert service_v1.predict("The bus is at gate 4.")["status"] == "uncertain"


def test_couldnt_be_happier_is_a_guess_in_v2(service):
    """V2 wrongly leans to anger here, but at least it is not confident, and no negation is reported."""
    r = service.predict("I couldn't be happier")
    assert (r["status"], r["uncertainty_reasons"]) == ("uncertain", ["low_margin"])


@pytest.mark.xfail(strict=True, reason="Known limit of V2: a neutral message that it calls joy")
def test_known_gap_of_v2(service):
    assert service.predict("The bus is at gate 4.")["status"] == "uncertain"


@pytest.mark.parametrize("message", ["asdfgh qwerty", "I miss you", "love you"])
def test_unknown_and_ambiguous_messages_are_uncertain(either, message):
    assert either.predict(message)["status"] == "uncertain"


@pytest.mark.xfail(strict=True, reason="Known limit: no tested signal caught these without too many false warnings")
@pytest.mark.parametrize("message", ["ok", "sure", "I feel nervous but excited about tomorrow", "I am not at all really very happy"])
def test_known_gaps(either, message):
    assert either.predict(message)["status"] == "uncertain"


@pytest.mark.parametrize(("text", "expected"), [
    ("i am not very happy", "i am not hiddenword hiddenword"),
    ("not sad but happy", "not hiddenword but happy"),
    ("not sad , happy", "not hiddenword , happy"),
    ("not a b c happy", "not hiddenword hiddenword hiddenword happy"),
    ("not sad and i am happy", "not hiddenword and i am happy"),
    ("cannot wait to see you", "cannot wait to see you"),
    ("see <URL> now", "see <URL> now"),
])
def test_scope(text, expected):
    assert hide_negated(text) == expected
