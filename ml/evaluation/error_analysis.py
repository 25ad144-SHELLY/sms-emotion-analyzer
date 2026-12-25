"""Phase 3 error analysis on the validation split. Read-only diagnostics: nothing is fitted."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from ml.evaluation.metrics import EMOTION_ORDER, LABEL_MAP
from ml.explainability.explain import content_tokens, explain

NEGATION_WORDS = (
    "not", "no", "never", "cannot", "nor", "neither", "none", "nothing", "nobody", "nowhere", "without",
)
NEGATION_RE = re.compile(r"\b(?:" + "|".join(NEGATION_WORDS) + r")\b", re.IGNORECASE)
NEGATION_WINDOW = 3  # a cue at most this many words before the deciding word
LOW_MARGIN = 1.0


def _rate(errors: np.ndarray, mask: np.ndarray) -> dict[str, Any]:
    n = int(mask.sum())
    return {"rows": n, "errors": int(errors[mask].sum()), "error_rate": float(errors[mask].mean()) if n else None}


def confusion_pairs(y: np.ndarray, pred: np.ndarray) -> list[dict[str, Any]]:
    total = int((y != pred).sum())
    pairs = [
        {
            "true": LABEL_MAP[a],
            "predicted": LABEL_MAP[b],
            "count": int(((y == a) & (pred == b)).sum()),
        }
        for a in LABEL_MAP for b in LABEL_MAP if a != b
    ]
    for p in pairs:
        p["share_of_errors"] = p["count"] / total
        true_id = EMOTION_ORDER.index(p["true"])
        p["share_of_true_class"] = p["count"] / int((y == true_id).sum())
    return sorted((p for p in pairs if p["count"]), key=lambda p: -p["count"])


def negated_deciding_word(text: str, explanation: dict[str, Any]) -> str | None:
    """The word contributing most to the prediction, if a negation cue closely precedes it."""
    if not explanation["terms"]:
        return None
    winner = explanation["predicted"]
    top = max(explanation["terms"], key=lambda t: t["contribution"][winner])
    word = top["term"].split()[0]
    tokens = text.lower().split()
    for i, tok in enumerate(tokens):
        if tok == word and any(NEGATION_RE.fullmatch(t) for t in tokens[max(0, i - NEGATION_WINDOW):i]):
            return top["term"]
    return None


def analyse(
    texts: list[str],
    y: np.ndarray,
    models: dict[str, tuple[Any, Any]],
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """Return ``(summary, error rows, label-review candidates)``. ``models['linearsvm']`` is analysed."""
    vec, clf = models["linearsvm"]
    x = vec.transform(texts)
    scores = clf.decision_function(x)
    pred = clf.predict(x)
    err = pred != y
    n_err = int(err.sum())
    ordered = np.sort(scores, axis=1)
    margin = ordered[:, -1] - ordered[:, -2]
    preds = {name: c.predict(v.transform(texts)) for name, (v, c) in models.items()}
    explanations = [explain(t, vec, clf, raw_sms=False) for t in texts]

    # --- negation ---
    has_neg = np.array([bool(NEGATION_RE.search(t)) for t in texts])
    neg_word = [negated_deciding_word(t, e) for t, e in zip(texts, explanations)]
    decided_neg = np.array([w is not None for w in neg_word])
    neg_idx = np.flatnonzero(has_neg)
    stripped = vec.transform([NEGATION_RE.sub(" ", texts[i]) for i in neg_idx])
    diff = abs(stripped - x[neg_idx])
    identical = int((diff.max(axis=1).toarray().ravel() < 1e-12).sum())
    negation = {
        "negation_words": list(NEGATION_WORDS),
        "negation_words_in_model_vocabulary": [w for w in NEGATION_WORDS if w in vec.vocabulary_],
        "rows_with_negation": _rate(err, has_neg),
        "rows_without_negation": _rate(err, ~has_neg),
        "rows_unchanged_when_negation_deleted": identical,
        "deciding_word_negated": _rate(err, decided_neg),
        "deciding_word_not_negated": _rate(err, ~decided_neg),
        "window_words": NEGATION_WINDOW,
    }

    # --- unknown vocabulary ---
    toks = [content_tokens(vec, t) for t in texts]
    unknown = [[w for w in ts if w not in vec.vocabulary_] for ts in toks]
    n_unknown = np.array([len(u) for u in unknown])
    oov_rate = np.array([len(u) / len(t) if t else 1.0 for u, t in zip(unknown, toks)])
    nnz = np.asarray(x.getnnz(axis=1))
    vocabulary = {
        "content_tokens": int(sum(map(len, toks))),
        "unknown_tokens": int(n_unknown.sum()),
        "unknown_token_rate": float(n_unknown.sum() / sum(map(len, toks))),
        "rows_with_no_known_features": int((nnz == 0).sum()),
        "by_unknown_share": {
            "0%": _rate(err, oov_rate == 0),
            "0-10%": _rate(err, (oov_rate > 0) & (oov_rate <= 0.10)),
            "10-25%": _rate(err, (oov_rate > 0.10) & (oov_rate <= 0.25)),
            ">25%": _rate(err, oov_rate > 0.25),
        },
    }

    # --- margins ---
    edges = [(0, .25), (.25, .5), (.5, 1), (1, 1.5), (1.5, 2), (2, np.inf)]
    low = margin < LOW_MARGIN
    margins = {
        "note": "Margin = top score minus second score. It is not a probability.",
        "by_margin": {
            (f"{a}-{b}" if np.isfinite(b) else f">={a}"): _rate(err, (margin >= a) & (margin < b)) for a, b in edges
        },
        "low_margin_threshold": LOW_MARGIN,
        "low_margin": {**_rate(err, low), "share_of_all_errors": float(err[low].sum() / n_err)},
        "high_margin": {**_rate(err, ~low), "share_of_all_errors": float(err[~low].sum() / n_err)},
    }

    # --- agreement between the three saved models ---
    stack = np.stack([preds[m] for m in ("linearsvm", "logreg", "mnb")])
    n_correct = (stack == y).sum(axis=0)
    unanimous = (stack == stack[0]).all(axis=0)
    agreement = {
        "all_three_agree": _rate(err, unanimous),
        "at_least_one_disagrees": _rate(err, ~unanimous),
        "models_correct_counts": {str(k): int((n_correct == k).sum()) for k in (3, 2, 1, 0)},
        "all_wrong_same_answer": int((unanimous & err).sum()),
        "svm_wrong_but_another_correct": int((err & (n_correct > 0)).sum()),
    }

    # --- message length ---
    words = np.array([len(t.split()) for t in texts])
    length = {k: _rate(err, m) for k, m in {
        "1-8 words": words <= 8, "9-16 words": (words > 8) & (words <= 16),
        "17-25 words": (words > 16) & (words <= 25), "26+ words": words > 25,
    }.items()}

    rows = pd.DataFrame({
        "validation_row": np.arange(len(texts)),
        "text": texts,
        "dataset_label": [LABEL_MAP[i] for i in y],
        "svm_prediction": [LABEL_MAP[i] for i in pred],
        "logreg_prediction": [LABEL_MAP[i] for i in preds["logreg"]],
        "mnb_prediction": [LABEL_MAP[i] for i in preds["mnb"]],
        "margin": margin.round(4),
        "has_negation": has_neg,
        "negated_deciding_word": [w or "" for w in neg_word],
        "unknown_tokens": [" ".join(u) for u in unknown],
        "top_terms_for_prediction": [
            "; ".join(
                f"{t['term']} {t['contribution'][e['predicted']]:+.2f}"
                for t in sorted(e["terms"], key=lambda t: -t["contribution"][e["predicted"]])[:4]
            ) for e in explanations
        ],
    })
    errors = rows[err].sort_values("margin", ascending=False)

    # Potential label noise: every model gives the same answer, it differs from the
    # dataset label, and the SVM is not on the fence. Candidates for a human to read.
    suspect = err & unanimous & (margin >= LOW_MARGIN)
    review = rows[suspect].sort_values("margin", ascending=False)
    label_noise = {
        "rule": f"all three models agree on a different label and SVM margin >= {LOW_MARGIN}",
        "candidates": int(suspect.sum()),
        "note": "Candidates for human review, not confirmed label errors. The models share features and "
                "training labels, so they can also be wrong together.",
    }

    summary = {
        "rows": len(texts),
        "errors": n_err,
        "confusion_pairs": confusion_pairs(y, pred),
        "negation": negation,
        "unknown_vocabulary": vocabulary,
        "margins": margins,
        "model_agreement": agreement,
        "label_noise": label_noise,
        "length": length,
    }
    return summary, errors, review
