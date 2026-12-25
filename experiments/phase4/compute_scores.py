"""Fit every configuration for one repeat and cache raw decision scores (training data only).

Usage: python experiments/phase4/compute_scores.py SEED
For each outer fold this stores inner out-of-fold scores (for choosing settings) and scores on the
held-out fold (for evaluation). No choice is made here.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
from ml.evaluation.data_access import install_test_lock, load_split  # noqa: E402

install_test_lock()

import numpy as np  # noqa: E402
from scipy.sparse import hstack  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402
from sklearn.svm import LinearSVC  # noqa: E402

from features import STOP_KEEP_NEGATION, mark_negation  # noqa: E402

CACHE = Path(__file__).parent / "cache"
TOKEN = r"(?u)(?:<url>|\b\w+\b)"  # Phase 2 token pattern
JOY, LOVE = 1, 2


def word_vec(stop) -> TfidfVectorizer:
    return TfidfVectorizer(ngram_range=(1, 2), min_df=3, stop_words=stop, sublinear_tf=True, token_pattern=TOKEN)


def char_vec() -> TfidfVectorizer:
    return TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=5, sublinear_tf=True)


# name -> (text view, word stopwords, add character grams)
FEATURES = {
    "base": ("plain", "english", False), "full": ("plain", None, False), "char": ("plain", "english", True),
    "negkeep": ("plain", STOP_KEEP_NEGATION, False), "negmark": ("marked", "english", False),
    "negmark_char": ("marked", "english", True),
}


def weights(y: np.ndarray, power: float) -> dict[int, float]:
    n = np.bincount(y, minlength=6)
    return {k: float((len(y) / (6 * n[k])) ** power) for k in range(6)}


def configs() -> list[tuple[str, str, float, float]]:
    """(features, classifier, C, class-weight power)"""
    out = [(f, "svm", c, 1.0) for f in FEATURES for c in (0.1, 0.3, 1.0, 3.0)]
    out += [("base", "logreg", c, 1.0) for c in (1.0, 3.0, 10.0, 30.0)]
    out += [("base", "svm", c, p) for c in (0.3, 1.0) for p in (0.5, 1.5)]
    return out


def key(cfg) -> str:
    return "|".join(map(str, cfg))


def build(cfg, y):
    _, kind, c, power = cfg
    if kind == "svm":
        return LinearSVC(C=c, class_weight=weights(y, power), max_iter=4000, dual="auto", random_state=42)
    return LogisticRegression(alpha=1 / c, max_iter=2000, class_weight=weights(y, power))


def featurise(name, views, fit, hold):
    view, stop, chars = FEATURES[name]
    vecs = [word_vec(stop)] + ([char_vec()] if chars else [])
    a = [v.fit_transform(views[view][fit]) for v in vecs]
    b = [v.transform(views[view][hold]) for v in vecs]
    return hstack(a).tocsr(), hstack(b).tocsr()


def score_all(views, y, fit, hold) -> dict[str, np.ndarray]:
    out = {}
    for name in FEATURES:
        a, b = featurise(name, views, fit, hold)
        for cfg in configs():
            if cfg[0] == name:
                out[key(cfg)] = build(cfg, y[fit]).fit(a, y[fit]).decision_function(b).astype(np.float32)
        if name == "char":  # joy-vs-love specialist for E4_pair
            jl = np.isin(y[fit], (JOY, LOVE))
            pair = LinearSVC(C=1.0, class_weight="balanced", max_iter=4000, dual="auto", random_state=42)
            out["pair"] = pair.fit(a[jl], y[fit][jl]).decision_function(b).astype(np.float32)
    return out


def main(seed: int) -> None:
    texts, y = load_split("train")
    views = {"plain": np.asarray(texts, dtype=object),
             "marked": np.asarray([mark_negation(t) for t in texts], dtype=object)}
    store: dict[str, np.ndarray] = {}
    for k, (tr, ho) in enumerate(StratifiedKFold(5, shuffle=True, random_state=seed).split(texts, y)):
        store[f"{k}/train"], store[f"{k}/hold"] = tr, ho
        for name, s in score_all(views, y, tr, ho).items():
            store[f"{k}/outer/{name}"] = s
        inner: dict[str, np.ndarray] = {}
        for a, b in StratifiedKFold(3, shuffle=True, random_state=seed).split(tr, y[tr]):
            for name, s in score_all(views, y, tr[a], tr[b]).items():
                inner.setdefault(name, np.zeros((len(tr), *s.shape[1:]), np.float32))[b] = s
        for name, s in inner.items():
            store[f"{k}/inner/{name}"] = s
        print(f"seed {seed} fold {k + 1}/5 done", flush=True)
    np.savez(CACHE / f"scores_{seed}.npz", **store)


if __name__ == "__main__":
    main(int(sys.argv[1]))
