"""Compare the signals with the old policy, following PROTOCOL.md.

Usage: python experiments/step2_uncertainty/analyse.py          training folds and design probes
       python experiments/step2_uncertainty/analyse.py --final  adds held-out probes and validation (rules already fixed)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from probes import DESIGN, FEELINGS, FRAMES, HELD_OUT, TRUST, WARN
from signals import ROOT, THRESHOLD, cache_names, signals
from ml.evaluation.data_access import install_test_lock, load_split

install_test_lock()

import numpy as np  # noqa: E402

from backend.app.text import plain_apostrophes  # noqa: E402
from ml.explainability.explain import load_model  # noqa: E402
from ml.preprocessing.preprocess import clean_text  # noqa: E402

HERE = Path(__file__).parent
SEEDS = (42, 43, 44)
LEVELS = {"S": (5, 10, 20, 40, 80), "M": (0.5, 0.75, 1.0)}


def flags(d) -> dict[str, np.ndarray]:
    out = {n: d[n.lower()].astype(bool) for n in ("N0", "N1", "N2", "N1w3", "N2w3")}
    out["O"] = d["top"] <= 0
    out |= {f"S<{k}": d["support"] < k for k in LEVELS["S"]}
    out |= {f"M>={r}": d["mixed"] >= r for r in LEVELS["M"]}
    if "logreg" in d:
        out["D"] = (d["logreg"] != d["pred"]) | (d["mnb"] != d["pred"])
    return out


def base(d) -> np.ndarray:
    return (d["margin"] >= THRESHOLD) & d["known"].astype(bool)


def counts(warn: np.ndarray, wrong: np.ndarray) -> dict[str, float]:
    return {"answered": float((~warn).mean()), "error_when_confident": float(wrong[~warn].mean()),
            "false_positives": int((warn & ~wrong).sum()), "false_negatives": int((~warn & wrong).sum()),
            "false_positive_rate": float(warn[~wrong].mean()), "false_negative_rate": float((~warn)[wrong].mean())}


def compare(runs) -> dict:
    """Extra warnings among otherwise confident answers, averaged over the repeats."""
    rng = np.random.default_rng(0)
    out = {}
    for name in flags(runs[0]):
        rows, gain = [], np.zeros(len(runs[0]["y"]))
        for d in runs:
            ok, wrong = base(d), d["pred"] != d["y"]
            f = flags(d)[name] & ok
            # The same number of extra warnings, spent on the lowest margins instead.
            alt = np.zeros(len(ok), bool)
            candidates = np.flatnonzero(ok)
            alt[candidates[np.argsort(d["margin"][candidates], kind="stable")[:f.sum()]]] = True
            gain += (f.astype(int) - alt) * wrong / len(runs)
            rows.append({"flagged": f.sum(), "caught": (f & wrong).sum(), "caught_by_margin": (alt & wrong).sum(),
                         "error_flagged": wrong[f].mean() if f.any() else 0, "error_rest": wrong[ok & ~f].mean(),
                         "share_of_correct_flagged": (f & ~wrong).sum() / (ok & ~wrong).sum()})
        boot = [gain[rng.integers(0, len(gain), len(gain))].sum() for _ in range(1000)]
        out[name] = {k: float(np.mean([r[k] for r in rows])) for k in rows[0]}
        out[name] |= {"gain_ci95": np.percentile(boot, [2.5, 97.5]).tolist()}
        out[name]["passes_rule_1"] = out[name]["gain_ci95"][0] > 0 and out[name]["share_of_correct_flagged"] <= 0.02
    return out


def probe_table(groups, model, n) -> tuple[dict, list]:
    summary, rows = {}, []
    for group, (wanted, messages) in groups.items():
        got = [signals(clean_text(plain_apostrophes(m))[0], *model, n) for m in messages]
        d = {k: np.array([g[k] for g in got], float) for k in got[0]}
        ok, f = base(d), flags(d)
        warned = {"old": ~ok, **{k: ~ok | v for k, v in f.items()}}
        summary[group] = {"wanted": wanted, "total": len(messages), "warned": {k: int(v.sum()) for k, v in warned.items()}}
        rows += [{"group": group, "wanted": wanted, "text": m, **{k: (None if v == float("inf") else v) for k, v in g.items()},
                  "warned": [k for k, v in warned.items() if v[i]]} for i, (m, g) in enumerate(zip(messages, got))]
    return summary, rows


def frame_groups() -> dict:
    out = {}
    for cue, (negated, plain) in FRAMES.items():
        for mark, label in (("'", "straight"), ("\u2019", "curly")):
            if mark == "'" or "'" in cue:
                out[f"{cue} ({label})"] = (WARN, [negated.format(w=w).replace("'", mark) for w in FEELINGS])
        out[f"{cue}: plain partner"] = (TRUST, [plain.format(w=w) for w in FEELINGS])
    return out


def main(final: bool) -> None:
    runs = [dict(np.load(HERE / "cache" / f"signals_{s}.npz")) for s in SEEDS]
    result = {"rows": len(runs[0]["y"]), "threshold": THRESHOLD, "rules": compare(runs)}
    pick = lambda d, names: ~base(d) | np.logical_or.reduce([flags(d)[n] for n in names]) if names else ~base(d)  # noqa: E731
    policies = {"old": [], "old + N0": ["N0"], "old + N1": ["N1"], "old + N2": ["N2"], "old + N1w3": ["N1w3"], "old + N2w3": ["N2w3"], "old + O": ["O"], "old + N2w3 + O": ["N2w3", "O"]}
    result["policies_training_cv"] = {
        p: {k: float(np.mean([counts(pick(d, n), d["pred"] != d["y"])[k] for d in runs])) for k in counts(pick(runs[0], n), runs[0]["pred"] != runs[0]["y"])}
        for p, n in policies.items()}
    vec, clf = load_model()
    model, n = (cache_names(vec), clf), len(runs[0]["y"])
    result["design"], result["design_rows"] = probe_table(DESIGN, model, n)
    if final:
        result["held_out"], result["held_out_rows"] = probe_table(HELD_OUT, model, n)
        result["frames"], _ = probe_table(frame_groups(), model, n)
        texts, y = load_split("validation")
        got = [signals(t, *model, n) for t in texts]
        d = {k: np.array([g[k] for g in got], float) for k in got[0]}
        result["policies_validation"] = {p: counts(pick(d, r), d["pred"] != y) for p, r in policies.items()}
    (HERE / "reports" / ("results.json" if final else "design_stage.json")).write_text(
        json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")

    print(f"{'rule':8}{'flagged':>9}{'caught':>8}{'margin':>8}{'gain 95% interval':>22}{'err flagged':>12}{'err rest':>9}{'% correct':>10}  passes 1")
    for k, r in result["rules"].items():
        print(f"{k:8}{r['flagged']:9.0f}{r['caught']:8.0f}{r['caught_by_margin']:8.0f}{r['gain_ci95'][0]:+12.0f}{r['gain_ci95'][1]:+10.0f}"
              f"{r['error_flagged']:12.1%}{r['error_rest']:9.1%}{r['share_of_correct_flagged']:10.1%}  {r['passes_rule_1']}")
    for part in ("policies_training_cv", "policies_validation"):
        for p, r in result.get(part, {}).items():
            print(f"{part[9:]:13}{p:18} answered {r['answered']:.1%}  error when confident {r['error_when_confident']:.2%}  "
                  f"FP {r['false_positives']:.0f} ({r['false_positive_rate']:.1%})  FN {r['false_negatives']:.0f} ({r['false_negative_rate']:.1%})")
    for part in ("design", "held_out", "frames"):
        for g, s in result.get(part, {}).items():
            print(f"{part:9}{g:30}{s['wanted']:6}{s['total']:3} ", " ".join(f"{k}:{v}" for k, v in s["warned"].items()))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main("--final" in sys.argv)
