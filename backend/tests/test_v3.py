"""What the backend does with a seven-emotion model.

V3 has not been trained yet, so these tests make a tiny stand-in from made-up messages, in a temporary folder.
"""

from __future__ import annotations

import hashlib

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC

from backend.app import config, service as service_module
from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.schemas import EMOTIONS
from backend.app.service import EmotionService, ModelLoadError
from helpers import browser, signup, without_accounts

NEUTRAL = "The meeting moved to room four"
TEXTS = {"sadness": "I feel lonely and sad", "joy": "I am happy and glad", "love": "my darling sweetheart",
         "anger": "I am furious with you", "fear": "scared and nervous today", "surprise": "wow how unexpected", "neutral": NEUTRAL}
EMPTY = {"count": 0, "sure": 0}


def release(monkeypatch, folder, texts=TEXTS):
    extractor = FeatureUnion([("word", TfidfVectorizer(ngram_range=(1, 2), dtype=np.float32)),
                              ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), dtype=np.float32))])
    model = LinearSVC(random_state=0).fit(extractor.fit_transform(texts.values()), range(len(texts)))
    (folder / "v3").mkdir()
    hashes = {}
    for name, value in (("v3/feature_extractor.joblib", extractor), ("v3/linear_svm.joblib", model)):
        joblib.dump(value, folder / name)
        hashes[name] = hashlib.sha256((folder / name).read_bytes()).hexdigest()
    monkeypatch.setitem(config.MODELS, "v3", hashes)
    monkeypatch.setitem(config.MARGIN_THRESHOLDS, "v3", 0.25)
    return {"model": "v3", "models_dir": folder}


@pytest.fixture
def v3(monkeypatch, tmp_path):
    return release(monkeypatch, tmp_path)


def test_v3_cannot_be_chosen_before_it_is_released():
    if config.is_released("v3"):
        pytest.skip("V3 has been released.")
    with pytest.raises(ValueError, match="EMOTIS_MODEL=v3 is not available"):
        Settings(model="v3")


def test_a_model_needs_its_hashes_and_its_threshold(monkeypatch, v3):
    monkeypatch.setitem(config.MARGIN_THRESHOLDS, "v3", None)
    with pytest.raises(ValueError, match="not available"):
        Settings(**v3)


def test_each_model_has_its_own_threshold(v3):
    assert (Settings().margin_threshold, Settings(model="v1").margin_threshold, Settings(**v3).margin_threshold) == (0.648, 0.648, 0.25)
    assert Settings(**v3, margin_threshold=1).margin_threshold == 1


@pytest.mark.parametrize("emotion", EMOTIONS)
def test_all_seven_emotions(v3, emotion):
    service = EmotionService(Settings(**v3))
    r = service.explain(TEXTS[emotion], None)
    assert r["emotion"] == emotion
    for scores in (r["scores"], r["intercepts"], r["omitted_contributions"], *(t["contributions"] for t in r["terms"])):
        assert tuple(scores) == EMOTIONS
    for e in EMOTIONS:
        assert r["intercepts"][e] + sum(t["contributions"][e] for t in r["terms"]) == pytest.approx(r["scores"][e], abs=1e-9)


def test_the_older_models_still_know_six(service, service_v1):
    for model in (service, service_v1):
        assert "neutral" not in model.emotions
        assert "neutral" not in model.predict(NEUTRAL)["scores"]


def test_api(v3):
    with TestClient(without_accounts(create_app(Settings(**v3))), base_url="http://127.0.0.1") as c:
        health = c.get("/api/health").json()
        assert (health["model"], health["emotions"]) == ("Linear SVM v3", list(EMOTIONS))
        assert c.post("/api/predict", json={"text": NEUTRAL}).json()["emotion"] == "neutral"
        batch = c.post("/api/batch-predict", json={"texts": list(TEXTS.values())}).json()
        assert [r["emotion"] for r in batch["results"]] == list(EMOTIONS)
        assert set(c.post("/api/explain", json={"text": NEUTRAL}).json()["intercepts"]) == set(EMOTIONS)


def test_a_six_emotion_model_is_refused_as_v3(monkeypatch, tmp_path):
    six = release(monkeypatch, tmp_path, {e: t for e, t in TEXTS.items() if e != "neutral"})
    with pytest.raises(ModelLoadError, match="expected emotions"):
        service_module.load_model(Settings(**six))


def test_an_altered_v3_file_is_refused(v3):
    path = v3["models_dir"] / "v3" / "linear_svm.joblib"
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(ModelLoadError, match="checksum"):
        service_module.load_model(Settings(**v3))


def test_neutral_is_saved_in_the_history(make_app, v3):
    app = make_app(**v3)
    with TestClient(app):
        ana = browser(app)
        signup(ana)
        ana.post("/api/predict", json={"text": NEUTRAL})
        totals = {e: EMPTY for e in EMOTIONS} | {"neutral": {"count": 3, "sure": 2}}
        assert ana.post("/api/history/files", json={"name": "a.csv", "skipped": 0, "emotions": totals}).json() == {"saved": True}
        saved = ana.get("/api/history").json()
        assert [m["emotion"] for m in saved["messages"]] == ["neutral"]
        assert saved["files"][0]["emotions"] == totals


def test_totals_without_neutral_are_the_same_entry_as_before(app):
    """Older websites and saved histories send six emotions. Adding an empty neutral must not make a second entry."""
    ana = browser(app)
    signup(ana)
    six = {e: EMPTY for e in EMOTIONS if e != "neutral"} | {"joy": {"count": 2, "sure": 1}}
    for emotions in (six, six | {"neutral": EMPTY}):
        assert ana.post("/api/history/files", json={"name": "a.csv", "skipped": 0, "emotions": emotions}).status_code == 200
    files = ana.get("/api/history").json()["files"]
    assert len(files) == 1 and files[0]["emotions"] == six | {"neutral": EMPTY}
