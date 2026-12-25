"""Score every Phase 4 system from the cached scores. Settings come from inner folds only."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
from ml.evaluation.data_access import install_test_lock, load_split  # noqa: E402

install_test_lock()

import numpy as np  # noqa: E402
from collections import Counter  # noqa: E402
from scipy.stats import t as student_t  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

from compute_scores import CACHE, JOY, LOVE, configs, key  # noqa: E402
from ml.evaluation.metrics import EMOTION_ORDER  # noqa: E402

OUT = Path(__file__).parent / "reports"
SEEDS, N_BOOT = (42, 43, 44), 1000
BASE = ("base", "svm", 1.0, 1.0)


def class_f1(y, p, w=None) -> np.ndarray:
    cm = np.bincount(y * 6 + p, weights=w, minlength=36).reshape(6, 6)
    return 2 * np.diag(cm) / np.maximum(cm.sum(0) + cm.sum(1), 1e-12)


def macro(y, p) -> float:
    return float(class_f1(y, p).mean())


def tune_offsets(s, y) -> np.ndarray:
    """Coordinate search for per-class offsets that maximise Macro F1 on inner scores."""
    off, best = np.zeros(6), macro(y, s.argmax(1))
    for _ in range(3):
        for k in range(6):
            for d in np.arange(-0.4, 0.41, 0.05):
                trial = off.copy()
                trial[k] = d
                m = macro(y, (s + trial).argmax(1))
                if m > best + 1e-9:
                    best, off = m, trial
    return off


def margins(s):
    o = np.sort(s, axis=1)
    return o[:, -1] - o[:, -2]


def ece(prob, y, bins=15) -> float:
    conf, ok = prob.max(1), prob.argmax(1) == y
    b = np.minimum((conf * bins).astype(int), bins - 1)
    return float(sum(abs(ok[b == i].mean() - conf[b == i].mean()) * (b == i).mean() for i in range(bins) if (b == i).any()))


def main() -> None:
    _, y = load_split("train")
    C = configs()
    svm = [c for c in C if c[1] == "svm"]
    grids = {
        "E0": [BASE],
        "E1_C": [c for c in svm if c[0] == "base" and c[3] == 1],
        "E1_char": [c for c in svm if c[0] == "char"],
        "E1_logreg": [c for c in C if c[1] == "logreg"],
        "E1_all": [c for c in C if c[0] in ("base", "full", "char") and c[3] == 1],
        "E2_keep": [("negkeep", "svm", 1.0, 1.0)],
        "E2_mark": [("negmark", "svm", 1.0, 1.0)],
        "E4_weight": [c for c in svm if c[0] == "base" and c[2] == 1.0],
        "E4_offset": [BASE], "E4_pair": [BASE], "E4_combo": svm,
    }
    offset_systems = {"E4_offset", "E4_combo"}
    pred = {n: np.full((3, len(y)), -1) for n in grids}
    chosen = {n: Counter() for n in grids}
    fold_f1 = {n: [] for n in grids}
    targets = (0.05, 0.03, 0.02)
    abst = {n: {t: [] for t in targets} for n in ("E0", "E1_all")}
    calib = {n: [] for n in ("E0", "E1_all")}

    for r, seed in enumerate(SEEDS):
        z = np.load(CACHE / f"scores_{seed}.npz")
        for k in range(5):
            tr, ho = z[f"{k}/train"], z[f"{k}/hold"]
            inner = {c: z[f"{k}/inner/{key(c)}"] for c in C}
            outer = {c: z[f"{k}/outer/{key(c)}"] for c in C}
            inner_f1 = {c: macro(y[tr], s.argmax(1)) for c, s in inner.items()}
            for name, grid in grids.items():
                c = max(grid, key=inner_f1.get)
                chosen[name][key(c)] += 1
                s = outer[c]
                if name in offset_systems:
                    s = s + tune_offsets(inner[c], y[tr])
                p = s.argmax(1)
                if name == "E4_pair":
                    top2 = np.sort(np.argsort(s, axis=1)[:, -2:], axis=1)
                    jl = (top2 == (JOY, LOVE)).all(1)
                    p = np.where(jl, np.where(z[f"{k}/outer/pair"] > 0, LOVE, JOY), p)
                pred[name][r, ho] = p
                fold_f1[name].append(macro(y[ho], p))
                if name in abst:
                    mi, ei = margins(inner[c]), inner[c].argmax(1) != y[tr]
                    mo, eo = margins(outer[c]), outer[c].argmax(1) != y[ho]
                    order = np.argsort(-mi)
                    risk = np.cumsum(ei[order]) / np.arange(1, len(order) + 1)
                    for t in targets:
                        ok = np.flatnonzero(risk <= t)
                        th = mi[order[ok[-1]]] if len(ok) else np.inf
                        keep = mo >= th
                        abst[name][t].append((th, keep.mean(), eo[keep].mean(), eo[~keep].mean()))
                    m = LogisticRegression(max_iter=2000).fit(inner[c], y[tr])
                    pr = m.predict_proba(outer[c])
                    e = np.exp(outer[c] - outer[c].max(1, keepdims=True))
                    raw = e / e.sum(1, keepdims=True)
                    calib[name].append((ece(raw, y[ho]), ece(pr, y[ho])))
        print(f"seed {seed} analysed", flush=True)

    rng = np.random.default_rng(0)
    boot = {n: np.zeros((N_BOOT, 6)) for n in grids}
    for b in range(N_BOOT):
        w = np.bincount(rng.integers(0, len(y), len(y)), minlength=len(y)).astype(float)
        for n in grids:
            boot[n][b] = np.mean([class_f1(y, pred[n][r], w) for r in range(3)], axis=0)

    base_cls = np.mean([class_f1(y, pred["E0"][r]) for r in range(3)], axis=0)
    systems = {}
    for n in grids:
        cls = np.mean([class_f1(y, pred[n][r]) for r in range(3)], axis=0)
        d = np.array(fold_f1[n]) - np.array(fold_f1["E0"])
        diff = (boot[n] - boot["E0"]).mean(1)
        lo, hi = np.percentile(diff, [2.5, 97.5])
        se = np.sqrt(d.var(ddof=1) * (1 / 15 + 1 / 4))  # Nadeau-Bengio correction, 5-fold
        p = float(2 * student_t.sf(abs(d.mean() / se), 14)) if se > 0 else 1.0
        dc = cls - base_cls
        others = [EMOTION_ORDER[i] for i in (0, 1, 3, 4) if dc[i] < -0.01]
        rec = {
            "macro_f1": float(cls.mean()), "fold_mean": float(np.mean(fold_f1[n])), "fold_sd": float(np.std(fold_f1[n], ddof=1)),
            "accuracy": float((pred[n] == y).mean()),
            "gain": float(dc.mean()), "gain_ci95": [float(lo), float(hi)], "folds_won": int((d > 0).sum()),
            "corrected_t_p": p, "per_class_f1": dict(zip(EMOTION_ORDER, map(float, cls))),
            "per_class_gain": dict(zip(EMOTION_ORDER, map(float, dc))),
            "love_gain_ci95": [float(v) for v in np.percentile((boot[n] - boot["E0"])[:, 2], [2.5, 97.5])],
            "surprise_gain_ci95": [float(v) for v in np.percentile((boot[n] - boot["E0"])[:, 5], [2.5, 97.5])],
            "chosen": dict(chosen[n].most_common()),
        }
        if n == "E0":
            rec["decision"] = "reference"
        elif n.startswith("E2"):
            rec["decision"] = "pending SMS labels (cost within 0.005)" if dc.mean() >= -0.005 else "rejected (costs more than 0.005)"
        else:
            rec["decision"] = "meets rule" if lo > 0 and max(dc[2], dc[5]) > 0 and not others else "does not meet rule"
        systems[n] = rec

    first = [f for f in fold_f1["E0"][:5]]
    phase3 = json.loads((ROOT / "reports" / "phase3_report.json").read_text(encoding="utf-8"))["cross_validation"]["folds"]
    out = {
        "e0_reproduces_phase3": bool(np.allclose(first, [f["linearsvm"]["macro_f1"] for f in phase3], atol=1e-5)),
        "systems": systems,
        "abstention": {n: {str(t): dict(zip(("threshold", "coverage", "error_when_answering", "error_when_abstaining"),
                                            np.mean(v, axis=0).tolist())) for t, v in d.items()} for n, d in abst.items()},
        "calibration_ece": {n: {"softmax_of_scores": float(np.mean(v, 0)[0]), "calibrated": float(np.mean(v, 0)[1])}
                            for n, v in calib.items()},
    }
    (OUT / "cv_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    np.savez_compressed(CACHE / "predictions.npz", y=y, **pred)
    print("E0 reproduces Phase 3:", out["e0_reproduces_phase3"])
    for n, s in systems.items():
        print(f"{n:10s} F1 {s['macro_f1']:.4f} gain {s['gain']:+.4f} [{s['gain_ci95'][0]:+.4f},{s['gain_ci95'][1]:+.4f}] "
              f"won {s['folds_won']}/15 p={s['corrected_t_p']:.3f} acc {s['accuracy']:.4f} "
              + " ".join(f"{e[:3]}{v:+.3f}" for e, v in s["per_class_gain"].items()) + f" | {s['decision']}")
        print("           chosen", dict(list(s["chosen"].items())[:4]))
    print(json.dumps({k: out[k] for k in ("abstention", "calibration_ece")}, indent=1))


if __name__ == "__main__":
    main()
