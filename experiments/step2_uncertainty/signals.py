"""The warning signals compared in Step 2, computed for one message."""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.uncertainty import HIDDEN, hide_negated  # noqa: E402
from ml.evaluation.error_analysis import negated_deciding_word  # noqa: E402
from ml.evaluation.metrics import EMOTION_ORDER  # noqa: E402
from ml.explainability.explain import explain  # noqa: E402

THRESHOLD = 0.648
TONE = {"joy": 1, "love": 1, "sadness": -1, "anger": -1, "fear": -1, "surprise": 0}


def cache_names(vectorizer: Any) -> Any:
    names = vectorizer.get_feature_names_out()
    vectorizer.get_feature_names_out = lambda: names
    return vectorizer


def confident(e: dict[str, Any], threshold: float = THRESHOLD) -> bool:
    return bool(e["terms"]) and e["margin"] >= threshold


def signals(text: str, vectorizer: Any, classifier: Any, n_docs: int) -> dict[str, Any]:
    """``text`` is already cleaned."""
    e = explain(text, vectorizer, classifier, raw_sms=False)
    win = e["predicted"]
    out = {"pred": EMOTION_ORDER.index(win), "margin": e["margin"], "known": bool(e["terms"]),
           "top": e["scores"][win],
           "n0": False, "n1": False, "n2": False, "n1w3": False, "n2w3": False, "support": math.inf, "mixed": 0.0}
    if not e["terms"]:
        return out
    deciding = max(e["terms"], key=lambda t: t["contribution"][win])
    top = deciding["contribution"][win]
    out["support"] = round((1 + n_docs) / math.exp(vectorizer.idf_[vectorizer.vocabulary_[deciding["term"]]] - 1) - 1)
    out["n0"] = negated_deciding_word(re.sub(r"[^\w\s]", " ", text), e) is not None
    if TONE[win] and top > 0:
        for t in e["terms"]:
            own = max(t["contribution"], key=t["contribution"].get)
            if TONE[own] == -TONE[win]:
                out["mixed"] = max(out["mixed"], t["contribution"][own] / top)
    for scope, suffix in ((5, ""), (3, "w3")):
        hidden_text = hide_negated(text, scope)
        if HIDDEN in hidden_text:
            h = explain(hidden_text, vectorizer, classifier, raw_sms=False)
            out["n1" + suffix] = deciding["term"] not in {t["term"] for t in h["terms"]}
            out["n2" + suffix] = h["predicted"] != win or not confident(h)
    return out
