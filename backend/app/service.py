"""Inference with the saved models. Nothing here trains, changes or saves a model."""

from __future__ import annotations

import hashlib
import io
import sys
from typing import Any

import joblib

from backend.app.config import MODELS, REPO_ROOT, Settings
from backend.app.schemas import EMOTIONS
from backend.app.text import plain_apostrophes
from backend.app.uncertainty import rests_on_negated_word

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.highlight import message_parts  # noqa: E402
from backend.app.model_v2 import WordAndCharacterModel  # noqa: E402
from ml.evaluation.metrics import EMOTION_ORDER, LABEL_IDS  # noqa: E402
from ml.explainability.explain import explain  # noqa: E402


class ModelLoadError(RuntimeError):
    """The model file is missing, altered or not the expected kind."""


class WordModel:
    """The V1 model: a linear SVM over words and word pairs."""

    def __init__(self, artifact: dict[str, Any]) -> None:
        self.vectorizer, self.classifier = artifact["vectorizer"], artifact["classifier"]
        # ``explain`` asks for all feature names on every call, and rebuilding the list took most of its time.
        names = self.vectorizer.get_feature_names_out()
        names.setflags(write=False)
        self.vectorizer.get_feature_names_out = lambda: names
        self.name: str = artifact["display_name"]
        self.emotions = EMOTION_ORDER
        self.features = len(self.vectorizer.vocabulary_)
        if list(self.classifier.classes_) != LABEL_IDS or self.classifier.coef_.shape != (6, self.features):
            raise ValueError("The model does not have the expected emotions and features.")

    def explain(self, text: str, every_word: bool = True) -> dict[str, Any]:
        """``explain`` cleans the text exactly once."""
        e = explain(plain_apostrophes(text), self.vectorizer, self.classifier, raw_sms=True)
        return e | {"knows_a_word": bool(e["terms"]), "negated": rests_on_negated_word(e, self.vectorizer)}

    def message_parts(self, text: str, e: dict[str, Any]) -> list[dict[str, Any]]:
        return message_parts(text, e["model_input"], {t["term"] for t in e["terms"]}, self.vectorizer)


def load_model(settings: Settings) -> WordModel | WordAndCharacterModel:
    artifacts = []
    for name, sha256 in MODELS[settings.model].items():
        try:
            data = (settings.models_dir / name).read_bytes()
        except OSError as exc:
            raise ModelLoadError("The model file could not be read.") from exc
        # Joblib files can run code when loaded, so only the known file is accepted.
        if hashlib.sha256(data).hexdigest() != sha256:
            raise ModelLoadError("The model file does not match its expected checksum.")
        artifacts.append(joblib.load(io.BytesIO(data)))
    try:
        if settings.model == "v1":
            return WordModel(*artifacts)
        emotions = EMOTION_ORDER if settings.model == "v2" else EMOTIONS
        return WordAndCharacterModel(*artifacts, name=f"Linear SVM {settings.model}", emotions=emotions)
    except ValueError as exc:
        raise ModelLoadError(str(exc)) from exc


class EmotionService:
    def __init__(self, settings: Settings) -> None:
        self.threshold = settings.margin_threshold
        self.model = load_model(settings)
        self.name, self.features, self.emotions = self.model.name, self.model.features, self.model.emotions

    def _analyse(self, text: str, every_word: bool) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return ``(prediction, full explanation)``."""
        e = self.model.explain(text, every_word)
        reasons = []
        if not e["knows_a_word"]:
            reasons.append("no_known_words")
        if e["margin"] < self.threshold:
            reasons.append("low_margin")
        if e["negated"]:
            reasons.append("possible_negation")
        prediction = {
            "emotion": e["predicted"],
            "runner_up": e["runner_up"],
            "status": "uncertain" if reasons else "confident",
            "uncertainty_reasons": reasons,
            "warnings": ["possible_negation"] if e["negated"] else [],
            "confidence": {"margin": e["margin"], "threshold": self.threshold, "is_probability": False},
            "scores": e["scores"],
        }
        return prediction, e

    def predict(self, text: str) -> dict[str, Any]:
        return self._analyse(text, every_word=False)[0]

    def explain(self, text: str, top_n: int | None) -> dict[str, Any]:
        """Prediction plus contributions. Intercept + shown terms + omitted terms = score, for every emotion."""
        prediction, e = self._analyse(text, every_word=True)
        shown = e["terms"] if top_n is None else e["terms"][:top_n]
        omitted = e["terms"][len(shown):]
        return prediction | {
            "model_input": e["model_input"],
            "message_parts": self.model.message_parts(text, e),
            "intercepts": e["intercepts"],
            "terms": [
                {"term": t["term"], "tfidf": t["tfidf"], "contributions": t["contribution"]} for t in shown
            ],
            "omitted_terms": len(omitted),
            "omitted_contributions": {
                k: float(sum(t["contribution"][k] for t in omitted)) for k in self.emotions
            },
            "unknown_tokens": e["unknown_tokens"],
        }
