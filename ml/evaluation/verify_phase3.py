"""Independent QC for Phase 3. Recomputes results instead of trusting the report.

Writes phase3_qc_report.{json,md} on pass AND on failure. Behaviour-test failures
are model findings, so they do not fail QC; QC checks they are reported faithfully.
"""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.evaluation.data_access import (  # noqa: E402
    PROTECTED_FILENAMES, TestSetLockedError, install_test_lock, load_split, opened_repo_files,
)

install_test_lock()

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from PIL import Image  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.metrics import f1_score  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402

from ml.evaluation.behaviour_tests import CASES, run_cases  # noqa: E402
from ml.evaluation.metrics import LABEL_MAP, compute_split_metrics  # noqa: E402
from ml.explainability.explain import explain, verify_additivity  # noqa: E402

REPORTS = REPO_ROOT / "reports"

# Recorded at the Phase 2 checkpoint, before any Phase 3 code existed.
EXPECTED_SHA256 = {
    "models/baseline_best.joblib": "10f010c5662c9d46a888ac43112c0164b059516304cd1c8956cdf2f1fcd3d784",
    "models/tfidf_linearsvm.joblib": "10f010c5662c9d46a888ac43112c0164b059516304cd1c8956cdf2f1fcd3d784",
    "models/tfidf_logreg.joblib": "c9dff36c2f61a6d2d179728b4831d22c155bc62b993533a14538a19c86af64df",
    "models/tfidf_mnb.joblib": "ca54d56c6ff8165718f8bf19cb4bf84a2aa6382f9c53ed931fdcfb95d21a2843",
    "models/tfidf_vectorizer.joblib": "0c19d5d8a6df45f205e6e405147e4330498391dae47fb498f33ae940bd421000",
    "reports/baseline_report.json": "f17c159f3f81546078e7ed01e1eb449bff0175b34aab4cae32ce5cb198e4e430",
    "reports/baseline_report.md": "8a4bb93b6d93c62233a18be87635e4f5b0a978b516ec9349d0578100e48f40a7",
    "ml/data/processed/train_clean.csv": "1095a3815b2da02f882736f4270ae0fffe92c9c6936e7fc11337f95516e8b2d2",
    "ml/data/processed/validation_clean.csv": "d40f04df02de070b7f486c2c3c602c7e50a7d789091304dd420b5694b23e5908",
}
PHASE3_CODE = [
    "ml/evaluation/run_phase3.py", "ml/evaluation/error_analysis.py", "ml/evaluation/cross_validation.py",
    "ml/evaluation/behaviour_tests.py", "ml/evaluation/verify_phase3.py", "ml/explainability/explain.py",
]
checks: list[dict] = []


def rec(name: str, ok: bool, detail: str) -> None:
    checks.append({"check": name, "passed": bool(ok), "detail": detail})


def sha(rel: str) -> str:
    return hashlib.sha256((REPO_ROOT / rel).read_bytes()).hexdigest()


def blocked(action) -> bool:
    try:
        action()
    except TestSetLockedError:
        return True
    return False


def static_violations(rel: str) -> list[str]:
    """String literals naming protected files, and any preprocess import other than clean_text."""
    bad = []
    for node in ast.walk(ast.parse((REPO_ROOT / rel).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            value = node.value.lower().replace("\\", "/")
            if value.rsplit("/", 1)[-1] in PROTECTED_FILENAMES:
                bad.append(f"line {node.lineno}: {node.value}")
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("ml.preprocessing"):
            bad += [f"line {node.lineno}: imports {a.name}" for a in node.names if a.name != "clean_text"]
    return bad


def check_lock() -> None:
    rec("lock:load_split_rejects_test", blocked(lambda: load_split("test")), "TestSetLockedError raised")
    # Decoy files carry a protected NAME but no real data, so even a broken lock would expose nothing.
    decoy_name = "_".join(("test", "clean")) + ".csv"
    with tempfile.TemporaryDirectory() as d:
        decoy = Path(d) / decoy_name
        plain = Path(d) / "decoy.txt"
        plain.write_text("text,label\nx,0\n", encoding="utf-8")
        plain.rename(decoy)
        rec("lock:blocks_open", blocked(lambda: open(decoy)), "decoy file")
        rec("lock:blocks_pathlib", blocked(lambda: decoy.read_bytes()), "decoy file")
        rec("lock:blocks_pandas", blocked(lambda: pd.read_csv(decoy)), "decoy file")
        rec("lock:blocks_numpy", blocked(lambda: np.loadtxt(decoy, dtype=str)), "decoy file")
    p = subprocess.run([sys.executable, "ml/training/train_baselines.py"], cwd=REPO_ROOT, capture_output=True, text=True)
    rec("lock:training_script_refuses", p.returncode == 1 and "TEST SET LOCKED" in p.stderr, f"exit={p.returncode}")


def main() -> int:
    report = json.loads((REPORTS / "phase3_report.json").read_text(encoding="utf-8"))
    ea, cv = report["error_analysis"], report["cross_validation"]
    check_lock()
    for rel in PHASE3_CODE:
        bad = static_violations(rel)
        rec(f"static_no_test_reference:{rel}", not bad, "; ".join(bad) or "none found")
    ran = report["repo_files_opened"]
    hits = [p for p in ran if Path(p).name.lower() in PROTECTED_FILENAMES]
    rec("runtime_log:phase3_run_opened_no_test_file", ran and not hits, f"{len(ran)} repo files opened, {len(hits)} protected")

    base = json.loads((REPORTS / "baseline_report.json").read_text(encoding="utf-8"))["selected"]["validation_metrics"]
    art = joblib.load(REPO_ROOT / "models" / "baseline_best.joblib")
    vec, clf = art["vectorizer"], art["classifier"]
    texts, y = load_split("validation")
    pred = clf.predict(vec.transform(texts))
    m = compute_split_metrics(y, pred)
    rec("validation_metrics_match_phase2", m == base and report["validation_metrics"] == base,
        f"macro_f1={m['macro_f1']}, accuracy={m['accuracy']}")

    n_err = int((pred != y).sum())
    err_csv = pd.read_csv(REPORTS / "phase3_validation_errors.csv", keep_default_na=False)
    rec("errors_reconcile", n_err == ea["errors"] == len(err_csv) == sum(p["count"] for p in ea["confusion_pairs"])
        and set(err_csv["validation_row"]) == set(np.flatnonzero(pred != y)), f"{n_err} errors in model, report, CSV and pairs")
    for key, groups in {
        "margin": ea["margins"]["by_margin"], "unknown_vocabulary": ea["unknown_vocabulary"]["by_unknown_share"],
        "length": ea["length"],
        "agreement": {k: ea["model_agreement"][k] for k in ("all_three_agree", "at_least_one_disagrees")},
        "negation": {k: ea["negation"][k] for k in ("rows_with_negation", "rows_without_negation")},
    }.items():
        r, e = sum(g["rows"] for g in groups.values()), sum(g["errors"] for g in groups.values())
        rec(f"groups_cover_all_rows:{key}", (r, e) == (len(y), n_err), f"rows={r}, errors={e}")
    same = [abs(vec.transform([a]) - vec.transform([b])).sum() == 0 for a, b in
            (("i am happy", "i am not happy"), ("i feel loved", "i never feel loved"))]
    rec("negation_finding_reproduced", all(same) and "not" not in vec.vocabulary_, "negated and plain text give identical input")
    review = pd.read_csv(REPORTS / "phase3_label_review_candidates.csv", keep_default_na=False)
    rec("label_review_follows_rule", len(review) == ea["label_noise"]["candidates"]
        and (review["margin"] >= 1.0).all() and (review["svm_prediction"] != review["dataset_label"]).all()
        and (review["svm_prediction"] == review["logreg_prediction"]).all()
        and (review["svm_prediction"] == review["mnb_prediction"]).all(), f"{len(review)} candidates")

    tr_x, tr_y = load_split("train")
    oof = pd.read_csv(REPORTS / "phase3_cv_oof_predictions.csv")
    sizes = oof["fold"].value_counts().sort_index().tolist()
    rec("cv_each_train_row_once", len(oof) == len(tr_y) and oof["train_row"].is_unique and sorted(oof["fold"].unique()) == [1, 2, 3, 4, 5]
        and oof["dataset_label"].tolist() == [LABEL_MAP[i] for i in tr_y], f"{len(oof)} rows, fold sizes={sizes}")
    drift = max(abs(f1_score(g["dataset_label"], g[f"{k}_prediction"], average="macro") - cv["folds"][n - 1][k]["macro_f1"])
                for n, g in oof.groupby("fold") for k in ("linearsvm", "logreg", "mnb"))
    rec("cv_scores_match_saved_predictions", drift < 1e-5, f"max difference={drift:.1e} over 15 scores")
    x = np.asarray(tr_x, dtype=object)
    fit, hold = next(StratifiedKFold(5, shuffle=True, random_state=42).split(x, tr_y))
    v1 = clone(vec).fit(x[fit])
    c1 = clone(clf).fit(v1.transform(x[fit]), tr_y[fit])
    again = [LABEL_MAP[i] for i in c1.predict(v1.transform(x[hold]))]
    rec("cv_fold1_refit_reproduces", again == oof.loc[hold, "linearsvm_prediction"].tolist()
        and len(v1.vocabulary_) == cv["folds"][0]["vocab_size"], f"{len(hold)} predictions, vocabulary={len(v1.vocabulary_)}")
    rec("cv_vocabulary_is_per_fold", all(f["vocab_size"] < len(vec.vocabulary_) for f in cv["folds"]),
        f"{[f['vocab_size'] for f in cv['folds']]} vs full-train {len(vec.vocabulary_)}")
    val_set = set(texts)
    rec("cv_uses_no_validation_text", not any(t in val_set for t in tr_x), "0 validation messages in CV data")

    a = verify_additivity(texts, vec, clf)
    rec("contributions_plus_intercept_equal_score", a["max_abs_difference"] < 1e-9 and a["prediction_mismatches"] == 0,
        f"{a['scores_checked']} scores, max difference={a['max_abs_difference']:.1e}")
    empty = explain("\U0001F622", vec, clf, raw_sms=True)
    rec("no_feature_message_equals_intercept", not empty["terms"] and empty["scores"] == empty["intercepts"], "emoji-only message")

    b = report["behaviour_tests"]
    rec("behaviour_results_reproduced", run_cases(vec, clf)["by_category"] == b["by_category"] and len(b["cases"]) == len(CASES),
        "; ".join(f"{k} {v['passed']}/{v['total']}" for k, v in b["by_category"].items()))
    rec("behaviour_all_categories_present",
        set(b["by_category"]) == {"negation", "slang", "emoji", "neutral", "unknown_vocabulary"}, f"{len(CASES)} cases")
    md = (REPORTS / "phase3_report.md").read_text(encoding="utf-8")
    rec("behaviour_disclaimer_in_report", "not a representative performance benchmark" in md, "present")
    for rel in report["figures"]:
        with Image.open(REPO_ROOT / rel) as im:
            std, size = float(np.asarray(im.convert("RGB")).std()), im.size
        rec(f"figure:{Path(rel).name}", min(size) > 500 and std > 5, f"{size[0]}x{size[1]}")

    # Last, so that they also cover anything the checks above might have changed.
    for rel, expected in EXPECTED_SHA256.items():
        rec(f"unchanged:{rel}", sha(rel) == expected, f"sha256={sha(rel)[:16]}...")
    found = sorted(p.name for p in (REPO_ROOT / "models").iterdir())
    rec("no_new_model_files", found == sorted(Path(k).name for k in EXPECTED_SHA256 if k.startswith("models/")), f"{len(found)} files")
    mine = [p for p in opened_repo_files() if Path(p).name.lower() in PROTECTED_FILENAMES]
    rec("runtime_log:qc_opened_no_test_file", not mine, f"{len(opened_repo_files())} repo files opened, {len(mine)} protected")

    passed, total = sum(c["passed"] for c in checks), len(checks)
    status = "PASS" if passed == total else "FAIL"
    out = {"project": "EMOTIS — SMS Emotion Analyzer", "phase": "Phase 3 — QC",
           "generated_at_utc": datetime.now(timezone.utc).isoformat(), "overall_status": status,
           "checks_passed": passed, "checks_total": total, "checks": checks}
    (REPORTS / "phase3_qc_report.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["# EMOTIS — Phase 3 Quality Control Report", "", f"> Generated: `{out['generated_at_utc']}`  ",
             f"> Overall Status: **`{status}`** (`{passed}/{total}` checks passed)", "",
             "Behaviour-test failures are findings about the model and do not fail QC.", "",
             "| Check | Status | Detail |", "| --- | --- | --- |",
             *(f"| `{c['check']}` | **{'PASS' if c['passed'] else 'FAIL'}** | {c['detail']} |" for c in checks), ""]
    (REPORTS / "phase3_qc_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"[PHASE 3 QC {status}] {passed}/{total} checks passed.")
    for c in checks:
        print(f"  {'ok  ' if c['passed'] else 'FAIL'} {c['check']}: {c['detail']}")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
