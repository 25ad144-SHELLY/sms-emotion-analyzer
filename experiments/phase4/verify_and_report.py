"""Independent checks on the Phase 4 cross-validation work, then the interim report."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
sys.path[:0] = [str(ROOT), str(HERE)]
from ml.evaluation.data_access import (  # noqa: E402
    PROTECTED_FILENAMES, TestSetLockedError, install_test_lock, load_split, opened_repo_files,
)

install_test_lock()

import numpy as np  # noqa: E402
from sklearn.metrics import f1_score  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402
from sklearn.svm import LinearSVC  # noqa: E402

from compute_scores import CACHE, word_vec  # noqa: E402
from features import map_emoji, mark_negation  # noqa: E402
from ml.explainability.explain import load_model  # noqa: E402
from system import EmotionSystem  # noqa: E402

OUT = HERE / "reports"
checks: list[tuple[str, bool, str]] = []


def rec(name, ok, detail) -> None:
    checks.append((name, bool(ok), str(detail)))


def run_checks(cv, rules) -> dict:
    changed = subprocess.run(["git", "diff", "--name-only", "phase3-baseline", "--", "ml", "models", "reports", "requirements.txt"],
                             cwd=ROOT, capture_output=True, text=True).stdout.split()
    rec("earlier_phases_unchanged", not changed, f"{len(changed)} files differ from tag phase3-baseline")
    best = hashlib.sha256((ROOT / "models/baseline_best.joblib").read_bytes()).hexdigest()
    rec("baseline_model_hash", best.startswith("10f010c5662c9d46"), best[:16])
    try:
        load_split("test")
        locked = False
    except TestSetLockedError:
        locked = True
    rec("test_split_refused", locked, "TestSetLockedError")
    bad = [f"{p.name}:{n.lineno}" for p in HERE.rglob("*.py") for n in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
           if isinstance(n, ast.Constant) and isinstance(n.value, str)
           and n.value.replace("\\", "/").rsplit("/", 1)[-1].lower() in PROTECTED_FILENAMES]
    rec("no_test_file_named_in_code", not bad, bad or "none")
    val_users = [p.name for p in HERE.glob("*.py") if 'load_split("validation")' in p.read_text(encoding="utf-8")
                 and p.name != Path(__file__).name]
    rec("validation_not_used_for_experiments", not val_users, val_users or "none")

    x, y = load_split("train")
    x = np.asarray(x, dtype=object)
    P = np.load(CACHE / "predictions.npz")
    rec("every_row_predicted_in_each_repeat", all((P[n] >= 0).all() for n in cv["systems"]), f"{len(y)} rows x 3")
    overlap = 0
    for s in (42, 43, 44):
        z = np.load(CACHE / f"scores_{s}.npz")
        overlap += sum(np.intersect1d(z[f"{k}/train"], z[f"{k}/hold"]).size for k in range(5))
    rec("no_fold_overlap", overlap == 0, overlap)
    drift = max(abs(np.mean([f1_score(y, P[n][r], average="macro") for r in range(3)]) - s["macro_f1"])
                for n, s in cv["systems"].items())
    rec("macro_f1_matches_sklearn", drift < 1e-9, f"max difference {drift:.1e}")
    tr, ho = next(StratifiedKFold(5, shuffle=True, random_state=43).split(x, y))
    v = word_vec("english")
    m = v.fit_transform(x[tr])
    for name, c in (("E0", 1.0), ("E1_C", 0.3)):
        clf = LinearSVC(C=c, class_weight="balanced", max_iter=4000, dual="auto", random_state=42).fit(m, y[tr])
        same = (clf.predict(v.transform(x[ho])) == P[name][1, ho]).mean()
        rec(f"refit_reproduces:{name}", same == 1.0, f"{same:.2%} of {len(ho)} predictions (repeat 2, fold 1)")

    # Is the borderline E1_C pass stable? New bootstrap seed, and each repeat on its own.
    rng = np.random.default_rng(7)
    f1 = lambda p, i: f1_score(y[i], p[i], average="macro")  # noqa: E731
    d = []
    for _ in range(300):
        i = rng.integers(0, len(y), len(y))
        d.append(np.mean([f1(P["E1_C"][r], i) - f1(P["E0"][r], i) for r in range(3)]))
    all_i = np.arange(len(y))
    robust = {"ci95_other_seed": np.percentile(d, [2.5, 97.5]).tolist(),
              "gain_by_repeat": [f1(P["E1_C"][r], all_i) - f1(P["E0"][r], all_i) for r in range(3)]}

    same = sum(map_emoji(t)[0] == " ".join(t.split()) for t in x)
    rec("emoji_map_never_changes_training_text", same == len(x), f"{same} of {len(x)} rows identical")
    rec("unit:negation_marking", mark_negation("i am not very happy") == "i am not very happy_neg"
        and mark_negation("not sad but happy") == "not sad_neg but happy", "scope and 'but'")
    rec("unit:emoji", map_emoji("❤️❤️")[0] == "loving loving" and map_emoji("👍🏽 ok") == ("ok", ["👍"])
        and map_emoji("at 5:30 (ok)")[0] == "at 5:30 (ok)" and map_emoji("😭")[1] == ["😭"], "modifiers, unknown and ambiguous")
    s = EmotionSystem(*load_model(), margin_threshold=rules["margin_threshold"])
    rec("unit:unsure", s.predict("I'm not happy")["emotion"] == "unsure" and s.predict("I'm happy")["emotion"] == "joy"
        and s.predict("zxcvb")["reasons"][0] == "no known words", "negated, plain and unknown")
    hits = [p for p in opened_repo_files() if Path(p).name.lower() in PROTECTED_FILENAMES]
    rec("no_test_file_opened", not hits, f"{len(opened_repo_files())} repo files opened")
    return robust


def report(cv, rules, robust) -> None:
    S, passed = cv["systems"], sum(c[1] for c in checks)
    sg = lambda v: f"{v:+.4f}"  # noqa: E731
    r = rules["negation_rule_cv_cost"]
    L = ["# EMOTIS Phase 4: interim report (TF-IDF only)", "",
         f"> Generated `{datetime.now(timezone.utc).isoformat()}`. Checks: **{passed}/{len(checks)} passed**.  ",
         "> Training data only. The validation and test sets were not used. SMS results are pending human labels.", "",
         "## Nested cross-validation (5 folds x 3 repeats)", "",
         "| System | Macro F1 | Gain over E0 | 95% interval | Folds won | Corrected t-test p | Love | Surprise | Decision |",
         "|---|---|---|---|---|---|---|---|---|"]
    for n, s in S.items():
        L.append(f"| {n} | {s['macro_f1']:.4f} | " + ("- | - | - | -" if n == "E0" else
                 f"{sg(s['gain'])} | {sg(s['gain_ci95'][0])} to {sg(s['gain_ci95'][1])} | {s['folds_won']}/15 | {s['corrected_t_p']:.3f}")
                 + f" | {s['per_class_f1']['love']:.3f} | {s['per_class_f1']['surprise']:.3f} | {s['decision']} |")
    e = S["E1_C"]
    L += ["", f"E1_all chose the same settings as E1_C in every fold, so it is not a second result: {S['E1_all']['chosen']}.", "",
          "### How solid is the E1_C pass?", "",
          f"It meets the pre-set rule, but only just. With another bootstrap seed the interval is {sg(robust['ci95_other_seed'][0])} to "
          f"{sg(robust['ci95_other_seed'][1])}; gains by repeat are {', '.join(sg(g) for g in robust['gain_by_repeat'])}. "
          f"The corrected t-test, which allows for refitting variation, gives p = {e['corrected_t_p']:.2f}. "
          f"Love gain interval {sg(e['love_gain_ci95'][0])} to {sg(e['love_gain_ci95'][1])}; Surprise "
          f"{sg(e['surprise_gain_ci95'][0])} to {sg(e['surprise_gain_ci95'][1])}. Several systems were compared, "
          "so treat it as a small, unproven gain.", "",
          "## Abstention (thresholds set on inner folds, measured on outer folds)", "",
          "| Model | Target error | Share answered | Error when answering | Error among 'unsure' |", "|---|---|---|---|---|"]
    for n in ("E0", "E1_all"):
        for t, a in cv["abstention"][n].items():
            L.append(f"| {'E0' if n == 'E0' else 'E1_C / E1_all'} | {float(t):.0%} | {a['coverage']:.1%} | {a['error_when_answering']:.1%} | {a['error_when_abstaining']:.1%} |")
    c = cv["calibration_ece"]["E0"]
    L += ["", f"Calibration error for E0 probabilities: {c['softmax_of_scores']:.3f} for a plain softmax of SVM scores, "
          f"{c['calibrated']:.3f} after calibration.", "",
          "These figures describe text like the training data. They do not carry over to real SMS without checking.", "",
          "## Negation rule", "",
          f"The rule flags {r['share_flagged']:.1%} of training rows. Their error rate is {r['error_rate_flagged']:.1%}, against "
          f"{r['error_rate_not_flagged']:.1%} for the rest, so against these labels the rule has no benefit. That is expected: the labels "
          "mostly ignore negation. Only human-labelled SMS can show whether it helps.", "",
          "## Handwritten behaviour cases", "",
          "38 probes already seen in Phase 3, written by the same author as the rules. **Not a benchmark.** "
          "Cells show correct / unsure / wrong. For neutral and unknown words, 'unsure' is the desired answer.", "",
          "| System | " + " | ".join(next(iter(rules["behaviour"].values()))) + " |", "|---|---|---|---|---|---|"]
    for n, b in rules["behaviour"].items():
        L.append(f"| {n} | " + " | ".join(f"{v['correct']} / {v['unsure']} / {v['wrong']}" for v in b.values()) + " |")
    L += ["", f"The combined system uses the {rules['target_error']:.0%} threshold ({rules['margin_threshold']:.3f}), which is provisional.", "",
          "| Message | Expected | E0 baseline | Combined system | Why unsure |", "|---|---|---|---|---|"]
    for k in rules["cases"]:
        L.append(f"| {k['text']} | {k['expected']} | {k['E0 baseline']} | {k['E0 + E2_rule + E3 + E5']} | {'; '.join(k['reasons'])} |")
    L += ["", "## Checks", "", "| Check | Result | Detail |", "|---|---|---|",
          *(f"| {n} | {'pass' if ok else '**FAIL**'} | {d} |" for n, ok, d in checks), ""]
    (OUT / "phase4_interim_report.md").write_text("\n".join(L), encoding="utf-8")


def main() -> int:
    cv = json.loads((OUT / "cv_results.json").read_text(encoding="utf-8"))
    rules = json.loads((OUT / "rules_results.json").read_text(encoding="utf-8"))
    robust = run_checks(cv, rules)
    report(cv, rules, robust)
    (OUT / "checks.json").write_text(json.dumps(
        {"checks": [{"check": n, "passed": ok, "detail": d} for n, ok, d in checks], "e1_c_robustness": robust}, indent=2), encoding="utf-8")
    for n, ok, d in checks:
        print("ok  " if ok else "FAIL", n, "|", d.encode("ascii", "replace").decode())
    print(robust)
    return 0 if all(c[1] for c in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
