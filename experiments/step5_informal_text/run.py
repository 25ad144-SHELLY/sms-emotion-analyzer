"""Refit the frozen settings on training folds and score altered held-out rows with every candidate.

Usage: python experiments/step5_informal_text/run.py SEED
"""

from __future__ import annotations

import sys
from pathlib import Path

from normalise import EMOJI_BY_EMOTION, ROOT, RULES, Known, emoji_emotions
from ml.evaluation.data_access import install_test_lock, load_split

install_test_lock()

import numpy as np  # noqa: E402
from scipy.sparse import hstack  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402

import alter  # noqa: E402
from ml.evaluation.metrics import EMOTION_ORDER  # noqa: E402
from ml.explainability.explain import load_model  # noqa: E402

CACHE = Path(__file__).parent / "cache"
THRESHOLD = 0.648
TEXT_RULES = ("ST0", "ST1", "ST2", "SL1", "SL2")


def answer(texts, vec, clf, extra=None) -> tuple[np.ndarray, np.ndarray]:
    """Predicted class, and whether the answer is confident."""
    x = vec.transform(texts)
    s = clf.decision_function(hstack([x, extra.transform(texts)]).tocsr() if extra else x)
    top = np.sort(s, axis=1)
    return s.argmax(1), (top[:, -1] - top[:, -2] >= THRESHOLD) & (np.diff(x.indptr) > 0)


def emoji_policies(texts, base, mapped) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """EM2 keeps the answer and doubts it on a conflict. EM3 lets the emoji decide only when the text alone is uncertain."""
    (p, c), (mp, mc) = base, mapped
    conflict = np.array([bool(e := emoji_emotions(t)) and EMOTION_ORDER[k] not in e for t, k in zip(texts, p)])
    return {"EM2": (p, c & ~conflict), "EM3": (np.where(c, p, mp), np.where(c, ~conflict, mc))}


def key_words(texts, vec, clf, rng) -> list[str | None]:
    """The single known word that did most for the baseline's answer, or a random content word if none is known."""
    x, names = vec.transform(texts).tocsr(), vec.get_feature_names_out()
    win = clf.decision_function(x).argmax(1)
    out = []
    for i, text in enumerate(texts):
        words = alter.content_words(text, ENGLISH_STOP_WORDS)
        row = x[i]
        gain = {names[j]: v * clf.coef_[win[i], j] for j, v in zip(row.indices, row.data)}
        known = [w for w in words if w in gain]
        out.append(max(known, key=gain.get) if known else str(rng.choice(words)) if words else None)
    return out


def conditions(texts, y, vec, clf, rng) -> dict[str, list[str]]:
    keys = key_words(texts, vec, clf, rng)
    out: dict[str, list[str]] = {k: [] for k in ("clean", "stretch_key", "stretch_any", "stretch_light", "gdrop", "vowels", "listed",
                                                 "emoji_agree", "emoji_other")}
    for text, key, label in zip(texts, keys, y):
        words = alter.content_words(text, ENGLISH_STOP_WORDS)
        many = int(rng.integers(2, 6))
        out["clean"].append(text)
        out["stretch_key"].append(alter.swap(text, key, alter.stretch(key, many, rng)) if key else text)
        anyone = str(rng.choice(words)) if words else None
        out["stretch_any"].append(alter.swap(text, anyone, alter.stretch(anyone, many, rng)) if anyone else text)
        out["stretch_light"].append(alter.swap(text, key, alter.stretch(key, 1, rng)) if key else text)
        out["gdrop"].append(alter.drop_g(text, ENGLISH_STOP_WORDS))
        out["vowels"].append(alter.swap(text, key, alter.drop_vowels(key)) if key else text)
        out["listed"].append(alter.abbreviate(text))
        own = EMOTION_ORDER[label]
        other = str(rng.choice([e for e in EMOTION_ORDER if e != own]))
        out["emoji_agree"].append(f"{text} {rng.choice(EMOJI_BY_EMOTION[own])}")
        out["emoji_other"].append(f"{text} {rng.choice(EMOJI_BY_EMOTION[other])}")
    return out


def main(seed: int) -> None:
    texts, y = load_split("train")
    x = np.asarray(texts, dtype=object)
    saved_vec, saved_clf = load_model()
    n = len(y)
    out: dict[str, np.ndarray] = {}

    def put(name: str, hold, value) -> None:
        out.setdefault(name, np.full(n, -1, np.int8))[hold] = value

    for k, (fit, hold) in enumerate(StratifiedKFold(5, shuffle=True, random_state=seed).split(x, y)):
        vec, clf = clone(saved_vec), clone(saved_clf)
        fitted = vec.fit_transform(x[fit])
        clf.fit(fitted, y[fit])
        chars = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=5, sublinear_tf=True)
        both = clone(saved_clf).fit(hstack([fitted, chars.fit_transform(x[fit])]).tocsr(), y[fit])
        known = Known(vec)
        put("fold", hold, k)
        clean = x[hold].tolist()
        for cond, altered in conditions(clean, y[hold], vec, clf, np.random.default_rng([seed, k])).items():
            put(f"applies|{cond}", hold, [a != b for a, b in zip(altered, clean)])
            base = answer(altered, vec, clf)
            results = {"BASE": base}
            if cond.startswith("emoji"):
                results["EM1"] = answer([RULES["EM1"](t, known) for t in altered], vec, clf)
                results |= emoji_policies(altered, base, results["EM1"])
            else:
                for rule in TEXT_RULES:
                    fixed = [RULES[rule](t, known) for t in altered]
                    put(f"changed|{rule}|{cond}", hold, [a != b for a, b in zip(fixed, altered)])
                    results[rule] = answer(fixed, vec, clf)
                results["CHAR"] = answer(altered, vec, both, chars)
            for name, (pred, conf) in results.items():
                put(f"pred|{name}|{cond}", hold, pred)
                put(f"conf|{name}|{cond}", hold, conf)
    CACHE.mkdir(exist_ok=True)
    np.savez_compressed(CACHE / f"run_{seed}.npz", y=y, **out)
    print(f"seed {seed}: clean accuracy {(out['pred|BASE|clean'] == y).mean():.4f}")


if __name__ == "__main__":
    main(int(sys.argv[1]))
