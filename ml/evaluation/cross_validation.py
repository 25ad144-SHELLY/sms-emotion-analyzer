"""Five-fold cross-validation on the training split only.

The frozen Phase 2 settings are re-fitted per fold to measure stability and to
collect out-of-fold errors. Nothing is tuned, selected or saved as a model.

Everything that learns from data (vocabulary, IDF, class weights, classifier) is
inside a per-fold Pipeline. The text cleaning in ``train_clean.csv`` is a fixed
row-by-row rule set that learns nothing, so it carries no information between folds.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.utils.class_weight import compute_sample_weight

from ml.evaluation.error_analysis import confusion_pairs
from ml.evaluation.metrics import EMOTION_ORDER, LABEL_MAP, compute_split_metrics

N_FOLDS = 5
SEED = 42


def cross_validate(
    texts: list[str],
    y: np.ndarray,
    models: dict[str, tuple[Any, Any]],
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Cross-validate unfitted clones of each saved model's configuration."""
    x = np.asarray(texts, dtype=object)
    fold_of = np.full(len(y), -1)
    times_predicted = np.zeros(len(y), dtype=int)
    oof = {m: np.full(len(y), -1) for m in models}
    margin = np.zeros(len(y))
    folds: list[dict[str, Any]] = []

    splitter = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    for k, (fit_idx, hold_idx) in enumerate(splitter.split(x, y), start=1):
        if np.intersect1d(fit_idx, hold_idx).size:
            raise RuntimeError("Fold overlap")
        fold_of[hold_idx] = k
        times_predicted[hold_idx] += 1
        record: dict[str, Any] = {"fold": k, "fit_rows": len(fit_idx), "held_out_rows": len(hold_idx)}
        for name, (vec, clf) in models.items():
            pipe = Pipeline([("tfidf", clone(vec)), ("clf", clone(clf))])  # clone() drops fitted state
            kwargs = {}
            if name == "mnb":  # Phase 2 balanced NB through sample weights
                kwargs["clf__sample_weight"] = compute_sample_weight("balanced", y[fit_idx])
            pipe.fit(x[fit_idx], y[fit_idx], **kwargs)
            pred = pipe.predict(x[hold_idx])
            oof[name][hold_idx] = pred
            m = compute_split_metrics(y[hold_idx], pred)
            record[name] = {
                "accuracy": m["accuracy"],
                "macro_f1": m["macro_f1"],
                "per_class_f1": {e: m["per_class"][e]["f1"] for e in EMOTION_ORDER},
            }
            if name == "linearsvm":
                record["vocab_size"] = len(pipe["tfidf"].vocabulary_)
                record["fit_macro_f1"] = float(f1_score(y[fit_idx], pipe.predict(x[fit_idx]), average="macro"))
                s = np.sort(pipe.decision_function(x[hold_idx]), axis=1)
                margin[hold_idx] = s[:, -1] - s[:, -2]
        folds.append(record)

    summary: dict[str, Any] = {
        "n_folds": N_FOLDS,
        "seed": SEED,
        "rows": len(y),
        "every_row_predicted_exactly_once": bool((times_predicted == 1).all()),
        "folds": folds,
        "models": {},
    }
    for name in models:
        f1s = np.array([f[name]["macro_f1"] for f in folds])
        accs = np.array([f[name]["accuracy"] for f in folds])
        per_class = {e: np.array([f[name]["per_class_f1"][e] for f in folds]) for e in EMOTION_ORDER}
        summary["models"][name] = {
            "macro_f1_mean": float(f1s.mean()), "macro_f1_std": float(f1s.std(ddof=1)),
            "accuracy_mean": float(accs.mean()), "accuracy_std": float(accs.std(ddof=1)),
            "per_class_f1_mean": {e: float(v.mean()) for e, v in per_class.items()},
            "per_class_f1_std": {e: float(v.std(ddof=1)) for e, v in per_class.items()},
        }
    delta = [f["linearsvm"]["macro_f1"] - f["logreg"]["macro_f1"] for f in folds]
    summary["svm_minus_logreg_macro_f1_by_fold"] = delta

    pred = oof["linearsvm"]
    err = pred != y
    low = margin < 1.0
    summary["svm_out_of_fold"] = {
        "errors": int(err.sum()),
        "confusion_pairs": confusion_pairs(y, pred),
        "low_margin_rows": int(low.sum()),
        "low_margin_share_of_errors": float(err[low].sum() / err.sum()),
    }
    unanimous = (oof["logreg"] == pred) & (oof["mnb"] == pred)
    suspect = err & unanimous & ~low
    summary["label_review_candidates"] = int(suspect.sum())

    frame = pd.DataFrame({
        "train_row": np.arange(len(y)),
        "fold": fold_of,
        "dataset_label": [LABEL_MAP[i] for i in y],
        **{f"{m}_prediction": [LABEL_MAP[i] for i in oof[m]] for m in models},
        "svm_margin": margin.round(4),
        "label_review_candidate": suspect,
    })
    return summary, frame
