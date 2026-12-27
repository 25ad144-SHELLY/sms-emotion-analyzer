"""The V2 model. Every message here is made up, so this says nothing about accuracy on real SMS."""

from __future__ import annotations

import joblib
import numpy as np
import pytest

from backend.app.config import REPO_ROOT
from backend.app.model_v2 import tidy
from ml.evaluation.metrics import EMOTION_ORDER
from test_service import MESSAGES

FOLDER = REPO_ROOT / "models" / "v2"


def test_scores_match_scikit_learn(service):
    x = joblib.load(FOLDER / "feature_extractor.joblib").transform([tidy(m) for m in MESSAGES])
    model = joblib.load(FOLDER / "linear_svm.joblib")
    for message, scores, label in zip(MESSAGES, model.decision_function(x), model.predict(x), strict=True):
        r = service.predict(message)
        assert [r["scores"][e] for e in EMOTION_ORDER] == pytest.approx(scores, abs=1e-12)
        assert r["emotion"] == EMOTION_ORDER[int(label)]
        top = np.sort(scores)
        assert r["confidence"]["margin"] == pytest.approx(top[-1] - top[-2], abs=1e-12)


def test_text_like_the_training_data_is_not_changed():
    """So the measured accuracy also holds for the text this service passes on."""
    for text in ("i feel so happy today", "im not sure i ll go but i didnt cry", "i don t feel loved"):
        assert tidy(text) == text


@pytest.mark.parametrize(("typed", "read"), [
    ("I don\u2019t  know\n", "I don't know"), ("don&rsquo;t &amp; won&#8217;t", "don't & won't"),
    ("<b>so happy</b> https://x.com/sad now", "so happy now"), ("HAPPY!!! \U0001f62d", "HAPPY!!! \U0001f62d"),
])
def test_tidy(typed, read):
    assert tidy(typed) == read


def test_explanations_list_whole_words_once(service):
    r = service.explain("Happy happy, don't be happy", None)
    assert sorted(t["term"] for t in r["terms"]) == ["be", "don't", "happy"]
    assert all(t["tfidf"] > 0 for t in r["terms"])


def test_the_deciding_word_comes_first(service):
    for message, word in (("I am so happy about my new job", "happy"), ("I feel so lonely tonight", "lonely"),
                          ("I'm terrified of the exam", "terrified")):
        assert service.explain(message, 1)["terms"][0]["term"] == word


def test_letters_alone_do_not_count_as_a_known_word(service):
    r = service.explain("asdfgh qwerty", None)
    assert r["terms"] != [] and r["unknown_tokens"] == ["asdfgh", "qwerty"]
    assert (r["status"], r["uncertainty_reasons"]) == ("uncertain", ["no_known_words", "low_margin"])


@pytest.mark.parametrize("message", ["\U0001f62d\U0001f62d", "\u0928\u092e\u0938\u094d\u0924\u0947", "!!!", "<b></b>"])
def test_without_any_feature_only_the_starting_scores_remain(service, message):
    r = service.explain(message, None)
    assert r["terms"] == [] and r["scores"] == r["intercepts"]
    assert "no_known_words" in r["uncertainty_reasons"]


@pytest.mark.parametrize("message", [*MESSAGES, "I don't feel happy", "I can't wait", "not " * 200])
def test_predict_agrees_with_explain(service, message):
    """predict skips the word shares when it can, which must not change its answer."""
    explained = service.explain(message, None)
    predicted = service.predict(message)
    assert predicted == {k: explained[k] for k in predicted}


@pytest.mark.parametrize("message", ["\u0130stanbul makes me happy", "I'M HAPPY", "a", "''", "it's' 'odd'", "stra\u00dfe happy"])
def test_unusual_text_still_adds_up(service, message):
    r = service.explain(message, None)
    for e in EMOTION_ORDER:
        assert r["intercepts"][e] + sum(t["contributions"][e] for t in r["terms"]) == pytest.approx(r["scores"][e], abs=1e-12)
    assert "".join(p["text"] for p in r["message_parts"]) == message
