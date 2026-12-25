"""Exact explanations for the EMOTIS linear model.

For a linear SVM over TF-IDF, each emotion's decision score is

    score = intercept + sum(tfidf_value * coefficient)

so every term's contribution is exact, not an approximation. Scores and margins
are NOT probabilities.

Usage: python ml/explainability/explain.py "I'm not happy about this"
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.evaluation.metrics import EMOTION_ORDER, LABEL_MAP  # noqa: E402
from ml.preprocessing.preprocess import clean_text  # noqa: E402

MODEL_PATH = REPO_ROOT / "models" / "baseline_best.joblib"


def load_model(path: Path = MODEL_PATH) -> tuple[Any, Any]:
    artifact = joblib.load(path)
    return artifact["vectorizer"], artifact["classifier"]


def content_tokens(vectorizer: Any, text: str) -> list[str]:
    """Unigrams left after the vectorizer's own lowercasing, tokenizing and stopword removal."""
    stop = vectorizer.get_stop_words() or frozenset()
    tokens = vectorizer.build_tokenizer()(vectorizer.build_preprocessor()(text))
    return [t for t in tokens if t not in stop]


def explain(
    text: str,
    vectorizer: Any,
    classifier: Any,
    *,
    raw_sms: bool,
    top_n: int | None = None,
) -> dict[str, Any]:
    """Explain one message.

    ``raw_sms=True`` applies ``clean_text`` first. Rows from the processed CSVs
    are already cleaned and must use ``raw_sms=False``: ``clean_text`` is not
    idempotent (a second pass strips the ``<URL>`` sentinel as if it were HTML).
    """
    cleaned = clean_text(text)[0] if raw_sms else text
    row = vectorizer.transform([cleaned]).tocsr()
    names = vectorizer.get_feature_names_out()
    contrib = classifier.coef_[:, row.indices] * row.data  # (classes, active terms)
    scores = classifier.intercept_ + contrib.sum(axis=1)
    order = np.argsort(-scores)
    win, second = int(order[0]), int(order[1])

    ranked = np.argsort(-np.abs(contrib[win] - contrib[second]))
    terms = [
        {
            "term": str(names[row.indices[j]]),
            "tfidf": float(row.data[j]),
            "contribution": {EMOTION_ORDER[k]: float(contrib[k, j]) for k in range(len(EMOTION_ORDER))},
            "pushes_winner_over_runner_up": float(contrib[win, j] - contrib[second, j]),
        }
        for j in (ranked if top_n is None else ranked[:top_n])
    ]
    tokens = content_tokens(vectorizer, cleaned)
    return {
        "input": text,
        "model_input": cleaned,
        "predicted": LABEL_MAP[int(classifier.classes_[win])],
        "runner_up": LABEL_MAP[int(classifier.classes_[second])],
        "margin": float(scores[win] - scores[second]),
        "scores": {EMOTION_ORDER[k]: float(scores[k]) for k in range(len(EMOTION_ORDER))},
        "intercepts": {EMOTION_ORDER[k]: float(classifier.intercept_[k]) for k in range(len(EMOTION_ORDER))},
        "terms": terms,
        "unknown_tokens": [t for t in tokens if t not in vectorizer.vocabulary_],
        "n_active_features": int(row.nnz),
    }


def verify_additivity(texts: list[str], vectorizer: Any, classifier: Any) -> dict[str, Any]:
    """Compare intercept + summed contributions with sklearn's decision_function."""
    official = classifier.decision_function(vectorizer.transform(texts))
    worst = 0.0
    prediction_mismatches = 0
    predictions = classifier.predict(vectorizer.transform(texts))
    for i, text in enumerate(texts):
        e = explain(text, vectorizer, classifier, raw_sms=False)
        for k, emotion in enumerate(EMOTION_ORDER):
            rebuilt = e["intercepts"][emotion] + sum(t["contribution"][emotion] for t in e["terms"])
            worst = max(worst, abs(rebuilt - official[i, k]))
        prediction_mismatches += e["predicted"] != LABEL_MAP[int(predictions[i])]
    return {
        "messages": len(texts),
        "scores_checked": len(texts) * len(EMOTION_ORDER),
        "max_abs_difference": worst,
        "prediction_mismatches": int(prediction_mismatches),
    }


def global_top_terms(vectorizer: Any, classifier: Any, n: int = 12) -> dict[str, list[dict[str, Any]]]:
    """Largest positive coefficients per emotion."""
    names = vectorizer.get_feature_names_out()
    return {
        emotion: [
            {"term": str(names[j]), "coefficient": float(classifier.coef_[k, j])}
            for j in np.argsort(-classifier.coef_[k])[:n]
        ]
        for k, emotion in enumerate(EMOTION_ORDER)
    }


def main() -> None:
    from ml.evaluation.data_access import install_test_lock

    install_test_lock()
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    e = explain(" ".join(sys.argv[1:]), *load_model(), raw_sms=True)
    print(f"Prediction: {e['predicted']}  (runner-up: {e['runner_up']}, margin {e['margin']:.3f}; not a probability)")
    print(f"Unknown tokens: {e['unknown_tokens'] or 'none'}")
    if not e["terms"]:
        print("No known features: this prediction comes from the intercepts alone.")
    w = e["predicted"]
    print(f"{'intercept':<24}{e['intercepts'][w]:+.4f}")
    for t in e["terms"]:
        print(f"{t['term']:<24}{t['contribution'][w]:+.4f}")
    print(f"{'= score for ' + w:<24}{e['scores'][w]:+.4f}")


if __name__ == "__main__":
    main()
