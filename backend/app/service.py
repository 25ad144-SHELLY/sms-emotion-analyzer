"""Inference with the existing Phase 2 model. Nothing here trains, changes or saves a model."""

from __future__ import annotations

import hashlib
import io
import sys
from typing import Any

import joblib

from backend.app.config import REPO_ROOT, Settings
from backend.app.text import plain_apostrophes
from backend.app.uncertainty import rests_on_negated_word

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.highlight import message_parts  # noqa: E402
from ml.evaluation.metrics import EMOTION_ORDER, LABEL_IDS  # noqa: E402
from ml.explainability.explain import explain  # noqa: E402


class ModelLoadError(RuntimeError):
    """The model file is missing, altered or not the expected kind."""


class EmotionService:
    def __init__(self, settings: Settings) -> None:
        self.threshold = settings.margin_threshold
        try:
            data = settings.model_path.read_bytes()
        except OSError as exc:
            raise ModelLoadError("The model file could not be read.") from exc
        # Joblib files can run code when loaded, so only the known file is accepted.
        if hashlib.sha256(data).hexdigest() != settings.model_sha256:
            raise ModelLoadError("The model file does not match its expected checksum.")
        artifact = joblib.load(io.BytesIO(data))
        self.vectorizer, self.classifier = artifact["vectorizer"], artifact["classifier"]
        # ``explain`` asks for all feature names on every call, and rebuilding the list took most of its time.
        names = self.vectorizer.get_feature_names_out()
        names.setflags(write=False)
        self.vectorizer.get_feature_names_out = lambda: names
        self.name: str = artifact["display_name"]
        self.features = len(self.vectorizer.vocabulary_)
        if list(self.classifier.classes_) != LABEL_IDS or self.classifier.coef_.shape != (6, self.features):
            raise ModelLoadError("The model does not have the expected emotions and features.")

    def _analyse(self, text: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return ``(prediction, full explanation)``. ``explain`` cleans the text exactly once."""
        e = explain(plain_apostrophes(text), self.vectorizer, self.classifier, raw_sms=True)
        reasons = []
        if not e["terms"]:
            reasons.append("no_known_words")
        if e["margin"] < self.threshold:
            reasons.append("low_margin")
        negated = rests_on_negated_word(e, self.vectorizer)
        if negated:
            reasons.append("possible_negation")
        prediction = {
            "emotion": e["predicted"],
            "runner_up": e["runner_up"],
            "status": "uncertain" if reasons else "confident",
            "uncertainty_reasons": reasons,
            "warnings": ["possible_negation"] if negated else [],
            "confidence": {"margin": e["margin"], "threshold": self.threshold, "is_probability": False},
            "scores": e["scores"],
        }
        return prediction, e

    def predict(self, text: str) -> dict[str, Any]:
        return self._analyse(text)[0]

    def explain(self, text: str, top_n: int | None) -> dict[str, Any]:
        """Prediction plus contributions. Intercept + shown terms + omitted terms = score, for every emotion."""
        prediction, e = self._analyse(text)
        shown = e["terms"] if top_n is None else e["terms"][:top_n]
        omitted = e["terms"][len(shown):]
        return prediction | {
            "model_input": e["model_input"],
            "message_parts": message_parts(text, e["model_input"], {t["term"] for t in e["terms"]}, self.vectorizer),
            "intercepts": e["intercepts"],
            "terms": [
                {"term": t["term"], "tfidf": t["tfidf"], "contributions": t["contribution"]} for t in shown
            ],
            "omitted_terms": len(omitted),
            "omitted_contributions": {
                k: float(sum(t["contribution"][k] for t in omitted)) for k in EMOTION_ORDER
            },
            "unknown_tokens": e["unknown_tokens"],
        }
