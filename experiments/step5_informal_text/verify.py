"""Independent checks of the Step 5 results. Recomputes with scikit-learn instead of reusing the analysis code.

Usage: python experiments/step5_informal_text/verify.py [folder with a second run of seed 42]
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from normalise import EMOJI_BY_EMOTION, ROOT, RULES, Known, map_emoji
from run import CACHE, conditions
from ml.evaluation.data_access import PROTECTED_FILENAMES, install_test_lock, load_split, opened_repo_files

install_test_lock()

import numpy as np  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.metrics import f1_score  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402

from ml.evaluation.metrics import EMOTION_ORDER  # noqa: E402
from ml.explainability.explain import load_model  # noqa: E402

HERE = Path(__file__).parent
checks: dict[str, tuple[bool, str]] = {}


def main() -> None:
    result = json.loads((HERE / "reports" / "results.json").read_text(encoding="utf-8"))
    runs = {s: dict(np.load(CACHE / f"run_{s}.npz")) for s in (42, 43, 44)}
    texts, y = load_split("train")
    x = np.asarray(texts, dtype=object)

    checks["every row predicted in each repeat"] = (all((r["pred|BASE|clean"] >= 0).all() for r in runs.values()), f"{len(y)} rows x 3")

    old = np.load(ROOT / "experiments" / "phase4" / "cache" / "predictions.npz")["E0"]
    agree = np.mean([(old[i] == r["pred|BASE|clean"]).mean() for i, r in enumerate(runs.values())])
    checks["baseline equals the stored Phase 4 baseline"] = (agree == 1, f"{agree:.2%} of answers equal")

    worst = 0.0
    for cond, table in result["conditions"].items():
        for system in ("BASE", "ST1", "ST2", "SL2", "CHAR"):
            keep = runs[42]["applies|" + cond] == 1 if cond in ("gdrop", "listed") else np.ones(len(y), bool)
            mine = np.mean([f1_score(y[keep], r[f"pred|{system}|{cond}"][keep], average="macro") for r in runs.values()])
            worst = max(worst, abs(mine - table[system]["macro_f1"]))
    checks["Macro F1 matches scikit-learn"] = (worst < 1e-6, f"largest difference {worst:.1e}")

    # Refit one fold with a plain pipeline and compare its answers, before and after a rule.
    fit, hold = list(StratifiedKFold(5, shuffle=True, random_state=43).split(x, y))[2]
    vec, clf = load_model()
    pipe = make_pipeline(clone(vec), clone(clf)).fit(x[fit], y[fit])
    known = Known(pipe[0])
    altered = conditions(x[hold].tolist(), y[hold], pipe[0], pipe[1], np.random.default_rng([43, 2]))
    same = [(pipe.predict(altered["stretch_key"]) == runs[43]["pred|BASE|stretch_key"][hold]).all(),
            (pipe.predict([RULES["ST1"](t, known) for t in altered["stretch_key"]]) == runs[43]["pred|ST1|stretch_key"][hold]).all(),
            (pipe.predict([map_emoji(t)[0] for t in altered["emoji_other"]]) == runs[43]["pred|EM1|emoji_other"][hold]).all()]
    checks["a separate refit gives the same answers"] = (all(same), f"{len(hold)} rows x 3 settings (repeat 2, fold 3)")

    squash = lambda t: re.sub(r"(.)\1+", r"\1", t)  # noqa: E731
    clean = altered["clean"]
    own = {e: set(v) for e, v in EMOJI_BY_EMOTION.items()}
    valid = {"stretching only repeats letters": all(squash(a) == squash(b) and len(a.split()) == len(b.split()) for c in ("stretch_key", "stretch_any", "stretch_light")
                                                    for a, b in zip(altered[c], clean)),
             "g-dropping only removes final g": all(all(p == q or p + "g" == q for p, q in zip(a.split(), b.split())) for a, b in zip(altered["gdrop"], clean)),
             "added emoji match or differ from the label as intended": all(
                 a[-1] in own[EMOTION_ORDER[k]] and b[-1] not in own[EMOTION_ORDER[k]]
                 for a, b, k in zip(altered["emoji_agree"], altered["emoji_other"], y[hold]))}
    checks.update({k: (v, f"{len(hold)} rows") for k, v in valid.items()})

    folder = next((Path(a) for a in sys.argv[1:] if not a.startswith("-")), None)
    if folder:
        again = np.load(folder / "run_42.npz")
        checks["a second full run is identical"] = (all((again[k] == runs[42][k]).all() for k in runs[42]), f"{len(runs[42])} arrays")

    changed = subprocess.run(["git", "diff", "--name-only", "phase3-baseline", "--", "ml", "models", "reports", "requirements.txt"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    checks["Phase 1-3 files unchanged"] = (not changed, f"{len(changed)} files differ from tag phase3-baseline")
    opened = {Path(p).name for p in opened_repo_files()}
    checks["no test, SMS or validation file opened"] = (
        not opened & (PROTECTED_FILENAMES | {"validation_clean.csv"}) and not any("/sms/" in p for p in opened_repo_files()), f"{len(opened)} files opened")

    for name, (ok, detail) in checks.items():
        print("pass" if ok else "FAIL", "|", name, "|", detail)
    (HERE / "reports" / "checks.json").write_text(json.dumps({k: {"passed": bool(v), "detail": d} for k, (v, d) in checks.items()}, indent=1), encoding="utf-8")

    print("\nReal training rows whose answer a rule changed (repeat 1):")
    for s in ("ST0", "ST1", "ST2", "SL1", "SL2"):
        a, b = runs[42]["pred|BASE|clean"], runs[42][f"pred|{s}|clean"]
        for i in np.flatnonzero(a != b):
            print(f"  {s} label {EMOTION_ORDER[y[i]]}, {EMOTION_ORDER[a[i]]} -> {EMOTION_ORDER[b[i]]}: {texts[i][:170]}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
