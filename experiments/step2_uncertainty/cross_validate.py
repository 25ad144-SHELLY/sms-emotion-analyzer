"""Fit the frozen settings on training folds and store every signal for each held-out row.

Usage: python experiments/step2_uncertainty/cross_validate.py SEED
"""

from __future__ import annotations

import sys
from pathlib import Path

from signals import ROOT, cache_names, signals
from ml.evaluation.data_access import install_test_lock, load_split

install_test_lock()

import numpy as np  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402
from sklearn.utils.class_weight import compute_sample_weight  # noqa: E402

from ml.explainability.explain import load_model  # noqa: E402

CACHE = Path(__file__).parent / "cache"
KEYS = ("pred", "margin", "known", "top", "n0", "n1", "n2", "n1w3", "n2w3", "support", "mixed")


def main(seed: int) -> None:
    texts, y = load_split("train")
    x = np.asarray(texts, dtype=object)
    saved = {k: load_model(ROOT / "models" / f) for k, f in
             {"svm": "baseline_best.joblib", "logreg": "tfidf_logreg.joblib", "mnb": "tfidf_mnb.joblib"}.items()}
    out = {k: np.zeros(len(y)) for k in (*KEYS, "logreg", "mnb")}
    for fit, hold in StratifiedKFold(5, shuffle=True, random_state=seed).split(x, y):
        for name, (vec, clf) in saved.items():
            v, c = clone(vec), clone(clf)
            weight = {"sample_weight": compute_sample_weight("balanced", y[fit])} if name == "mnb" else {}
            c.fit(v.fit_transform(x[fit]), y[fit], **weight)
            if name != "svm":
                out[name][hold] = c.predict(v.transform(x[hold]))
                continue
            cache_names(v)
            for i in hold:
                for k, value in signals(x[i], v, c, len(fit)).items():
                    out[k][i] = value
    CACHE.mkdir(exist_ok=True)
    np.savez_compressed(CACHE / f"signals_{seed}.npz", y=y, **out)
    print(f"seed {seed}: accuracy {(out['pred'] == y).mean():.4f}")


if __name__ == "__main__":
    main(int(sys.argv[1]))
