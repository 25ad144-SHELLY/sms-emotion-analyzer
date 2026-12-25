"""Shared classification metrics for EMOTIS baseline training.

All metrics are computed from already-produced predictions. This module never
loads datasets, never fits vectorizers, and never inspects the test split.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)

LABEL_MAP: dict[int, str] = {
    0: "sadness",
    1: "joy",
    2: "love",
    3: "anger",
    4: "fear",
    5: "surprise",
}
LABEL_IDS: list[int] = [0, 1, 2, 3, 4, 5]
EMOTION_ORDER: list[str] = [LABEL_MAP[i] for i in LABEL_IDS]


def per_class_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, dict[str, float]]:
    """Precision / recall / F1 / support for each emotion id."""
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=LABEL_IDS,
        average=None,
        zero_division=0,
    )
    out: dict[str, dict[str, float]] = {}
    for i, lid in enumerate(LABEL_IDS):
        out[LABEL_MAP[lid]] = {
            "label_id": lid,
            "precision": round(float(precision[i]), 6),
            "recall": round(float(recall[i]), 6),
            "f1": round(float(f1[i]), 6),
            "support": int(support[i]),
        }
    return out


def compute_split_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    """Full metric payload for one split (validation or test)."""
    y_true = np.asarray(y_true, dtype=int)
    y_pred = np.asarray(y_pred, dtype=int)
    per_class = per_class_metrics(y_true, y_pred)
    report = classification_report(
        y_true,
        y_pred,
        labels=LABEL_IDS,
        target_names=EMOTION_ORDER,
        digits=4,
        zero_division=0,
        output_dict=True,
    )
    return {
        "n_rows": int(len(y_true)),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 6),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 6),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 6),
        "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 6),
        "per_class": per_class,
        "love": per_class["love"],
        "surprise": per_class["surprise"],
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=LABEL_IDS).tolist(),
        "classification_report": report,
    }


def selection_key(metrics: dict[str, Any]) -> tuple[float, float]:
    """Sort key: higher validation Macro-F1, then higher balanced accuracy."""
    return (float(metrics["macro_f1"]), float(metrics["balanced_accuracy"]))
