from __future__ import annotations

import hashlib

import joblib
import numpy as np
import pytest

from backend.app.config import MODELS, REPO_ROOT, Settings
from backend.app.service import EmotionService, ModelLoadError
from ml.evaluation.data_access import opened_repo_files
from ml.evaluation.metrics import EMOTION_ORDER
from ml.preprocessing.preprocess import clean_text

MESSAGES = [
    "I'm happy", "I am so happy about my new job", "I'm not happy about this", "ok", "asdfgh qwerty", "😭😭",
    "नमस्ते", "I feel nervous but excited about tomorrow", "Look at https://example.com now, I am so angry!",
    "<b>I love you</b> &amp; miss you", "HAPPY " * 300,
]


def test_v1_scores_match_scikit_learn(service_v1):
    model = joblib.load(REPO_ROOT / "models" / "baseline_best.joblib")
    x = model["vectorizer"].transform([clean_text(m)[0] for m in MESSAGES])
    expected, labels = model["classifier"].decision_function(x), model["classifier"].predict(x)
    for message, scores, label in zip(MESSAGES, expected, labels, strict=True):
        r = service_v1.predict(message)
        assert [r["scores"][e] for e in EMOTION_ORDER] == pytest.approx(scores, abs=1e-12)
        assert r["emotion"] == EMOTION_ORDER[label]
        top = np.sort(scores)
        assert r["confidence"]["margin"] == pytest.approx(top[-1] - top[-2], abs=1e-12)


@pytest.mark.parametrize("top_n", [1, 2, None])
def test_contributions_add_up_exactly(either, top_n):
    for message in MESSAGES:
        r = either.explain(message, top_n)
        for e in EMOTION_ORDER:
            total = r["intercepts"][e] + sum(t["contributions"][e] for t in r["terms"]) + r["omitted_contributions"][e]
            assert total == pytest.approx(r["scores"][e], abs=1e-12)
        assert top_n is None or len(r["terms"]) <= top_n
        assert top_n is not None or r["omitted_terms"] == 0


def test_v1_message_is_cleaned_once(service_v1):
    # A second cleaning pass would strip <URL> as if it were HTML.
    assert "<URL>" in service_v1.explain("see https://example.com", None)["model_input"]


@pytest.mark.parametrize(("message", "status", "reasons"), [
    ("I'm happy", "confident", []),
    ("I am so happy about my new job", "uncertain", ["low_margin"]),
    ("asdfgh qwerty", "uncertain", ["no_known_words", "low_margin"]),
    ("😭😭", "uncertain", ["no_known_words", "low_margin"]),
])
def test_v1_uncertainty(service_v1, message, status, reasons):
    r = service_v1.predict(message)
    assert (r["status"], r["uncertainty_reasons"]) == (status, reasons)


def test_threshold_is_configurable():
    strict = EmotionService(Settings(margin_threshold=5)).predict("I'm happy")
    assert (strict["emotion"], strict["status"]) == ("joy", "uncertain")
    off = EmotionService(Settings(margin_threshold=0))
    assert off.predict("Thank you.")["status"] == "confident"
    assert off.predict("asdfgh qwerty")["uncertainty_reasons"] == ["no_known_words"]


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf")])
def test_bad_threshold_is_refused(value):
    with pytest.raises(ValueError):
        Settings(margin_threshold=value)


@pytest.mark.parametrize("message", ["I'm not happy about this", "I'm not happy!"])
def test_a_negated_answer_is_never_confident(either, message):
    r = either.predict(message)
    assert (r["emotion"], r["status"], r["warnings"]) == ("joy", "uncertain", ["possible_negation"])
    assert r["uncertainty_reasons"] == ["possible_negation"]


def test_no_negation_warning(either):
    assert either.predict("I'm happy")["warnings"] == []


@pytest.mark.parametrize(("model", "altered"), [(m, f) for m in ("v1", "v2") for f in MODELS[m]])
def test_missing_or_altered_model_is_refused(tmp_path, model, altered):
    with pytest.raises(ModelLoadError, match="could not be read"):
        EmotionService(Settings(model=model, models_dir=tmp_path))
    for name in MODELS[model]:
        copy = tmp_path / name
        copy.parent.mkdir(exist_ok=True)
        copy.write_bytes((Settings().models_dir / name).read_bytes() + (b"x" if name == altered else b""))
    with pytest.raises(ModelLoadError, match="checksum"):
        EmotionService(Settings(model=model, models_dir=tmp_path))


def test_choosing_the_model(monkeypatch):
    monkeypatch.delenv("EMOTIS_MODEL", raising=False)
    assert Settings.from_env().model == Settings().model == "v2"
    monkeypatch.setenv("EMOTIS_MODEL", " V1 ")
    assert Settings.from_env().model == "v1"
    monkeypatch.setenv("EMOTIS_MODEL", "v4")
    with pytest.raises(ValueError, match="EMOTIS_MODEL must be one of: v1, v2, v3"):
        Settings.from_env()


def test_no_data_files_opened_and_models_unchanged(either):
    either.predict("I'm happy")
    opened = [f for f in opened_repo_files() if f.endswith((".csv", ".xlsx", ".xml"))]
    assert opened == []
    for files in MODELS.values():
        for name, sha256 in files.items():
            if sha256 is None:  # not released, so there must be no file that looks as if it was
                assert not (Settings().models_dir / name).exists()
                continue
            assert hashlib.sha256((Settings().models_dir / name).read_bytes()).hexdigest() == sha256
