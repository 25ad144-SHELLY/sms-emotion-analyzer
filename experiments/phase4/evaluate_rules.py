"""Cost of the negation rule in cross-validation, and behaviour cases for each variant.

Behaviour cases are the 38 handwritten Phase 3 probes. They were seen before Phase 4 was designed, so
they illustrate behaviour and are not evidence of accuracy.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
from ml.evaluation.data_access import install_test_lock, load_split  # noqa: E402

install_test_lock()

import numpy as np  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402
from sklearn.svm import LinearSVC  # noqa: E402

from compute_scores import word_vec  # noqa: E402
from features import STOP_KEEP_NEGATION, mark_negation  # noqa: E402
from ml.evaluation.behaviour_tests import ABSTAIN, CASES  # noqa: E402
from ml.evaluation.error_analysis import negated_deciding_word  # noqa: E402
from ml.evaluation.metrics import LABEL_MAP  # noqa: E402
from ml.explainability.explain import explain, load_model  # noqa: E402
from ml.preprocessing.preprocess import clean_text  # noqa: E402
from system import UNSURE, EmotionSystem  # noqa: E402

OUT = Path(__file__).parent / "reports"
TARGET = "0.03"


def rule_cost(texts, y, vec, clf) -> dict:
    flagged = np.zeros(len(y), bool)
    wrong = np.zeros(len(y), bool)
    x = np.asarray(texts, dtype=object)
    for tr, ho in StratifiedKFold(5, shuffle=True, random_state=42).split(x, y):
        v = clone(vec).fit(x[tr])
        c = clone(clf).fit(v.transform(x[tr]), y[tr])
        names, m = v.get_feature_names_out(), v.transform(x[ho]).tocsr()
        pred = c.predict(m)
        wrong[ho] = pred != y[ho]
        for j, i in enumerate(ho):
            row = m[j]
            if row.nnz:
                top = names[row.indices[np.argmax(c.coef_[pred[j], row.indices] * row.data)]]
                stub = {"predicted": LABEL_MAP[pred[j]], "terms": [{"term": top, "contribution": {LABEL_MAP[pred[j]]: 1.0}}]}
                flagged[i] = negated_deciding_word(x[i], stub) is not None
    return {"rows_flagged": int(flagged.sum()), "share_flagged": float(flagged.mean()),
            "error_rate_flagged": float(wrong[flagged].mean()), "error_rate_not_flagged": float(wrong[~flagged].mean())}


def outcome(expected, predicted) -> str:
    if predicted == UNSURE:
        return "unsure"
    return "correct" if expected != ABSTAIN and predicted in expected else "wrong"


def main() -> None:
    texts, y = load_split("train")
    vec, clf = load_model()
    cost = rule_cost(texts, y, vec, clf)
    print("negation rule in CV:", cost)
    th = json.loads((OUT / "cv_results.json").read_text(encoding="utf-8"))["abstention"]["E0"][TARGET]["threshold"]

    def fitted(stop, view):
        v = word_vec(stop)
        m = v.fit_transform([view(t) for t in texts])
        return v, LinearSVC(C=1.0, class_weight="balanced", max_iter=4000, dual="auto", random_state=42).fit(m, y)

    keep, mark = fitted(STOP_KEEP_NEGATION, str), fitted("english", mark_negation)
    off = dict(use_emoji=False, negation_rule=False, abstain_without_evidence=False)
    full = EmotionSystem(vec, clf, margin_threshold=th)
    variants = {
        "E0 baseline": lambda t: EmotionSystem(vec, clf, **off).predict(t)["emotion"],
        "E2_keep": lambda t: explain(t, *keep, raw_sms=True)["predicted"],
        "E2_mark": lambda t: explain(mark_negation(clean_text(t)[0]), *mark, raw_sms=False)["predicted"],
        "E3 emoji map": lambda t: EmotionSystem(vec, clf, **{**off, "use_emoji": True}).predict(t)["emotion"],
        "E0 + E2_rule + E3 + E5": lambda t: full.predict(t)["emotion"],
    }
    table, cases = {}, []
    for name, f in variants.items():
        table[name] = {}
        for i, (cat, text, exp) in enumerate(CASES):
            p = f(text)
            o = outcome(exp, p)
            d = table[name].setdefault(cat, {"correct": 0, "unsure": 0, "wrong": 0})
            d[o] += 1
            if len(cases) <= i:
                cases.append({"category": cat, "text": text, "expected": "unsure" if exp == ABSTAIN else "/".join(exp)})
            cases[i][name] = f"{p} ({o})"
        print(name, table[name])
    for c, (_, t, _) in zip(cases, CASES):
        c["reasons"] = full.predict(t)["reasons"]
    (OUT / "rules_results.json").write_text(json.dumps(
        {"negation_rule_cv_cost": cost, "margin_threshold": th, "target_error": float(TARGET), "behaviour": table,
         "cases": cases}, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
