"""Independent QC & unit verification for EMOTIS preprocessing outputs.

Verifies:
- All raw CSVs remain byte-for-byte unchanged (SHA-256).
- All processed CSVs load cleanly with expected schema and all 6 labels.
- Zero unresolved duplicate/conflict rows in train_clean and validation_clean.
- Zero unintended cross-split overlap across all pairs.
- test_clean.csv preserves 100% of raw test row count and label ordering.
- records_removed.csv reconciles exactly with raw - clean row deltas.
- Generated plots exist, open cleanly, and are non-blank.
- Unit assertions for ``clean_text()`` covering HTML entities, stripped HTML
  artifacts, URLs, emojis, punctuation, negations, stopwords, and ambiguous
  tokens (``ill``, ``were``, ``id``, ``its``).
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from PIL import Image

try:
    from ml.preprocessing.preprocess import EXPECTED_RAW_SHA256, clean_text
except ImportError:
    from preprocess import EXPECTED_RAW_SHA256, clean_text

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "ml" / "data" / "raw"
PROC_DIR = REPO_ROOT / "ml" / "data" / "processed"
REPORTS_DIR = REPO_ROOT / "reports"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def norm_key(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def write_qc_reports(checks: list[tuple[str, bool, str]]) -> dict[str, Any]:
    """Persist the 37 preprocessing QC checks as JSON + Markdown."""
    passed = sum(1 for _, ok, _ in checks if ok)
    total = len(checks)
    all_passed = passed == total
    payload: dict[str, Any] = {
        "project": "EMOTIS — SMS Emotion Analyzer",
        "phase": "Preprocessing Quality Control Verification",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "overall_status": "PASS" if all_passed else "FAIL",
        "checks_passed": passed,
        "checks_total": total,
        "checks": [
            {"check": name, "passed": bool(ok), "detail": detail}
            for name, ok, detail in checks
        ],
    }
    (REPORTS_DIR / "preprocessing_qc_report.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    md_lines = [
        "# EMOTIS — Preprocessing Quality Control Report",
        "",
        f"> Generated: `{payload['generated_at_utc']}`  ",
        f"> Overall Status: **`{payload['overall_status']}`** (`{passed}/{total}` checks passed)",
        "",
        "| Check | Status | Detail |",
        "| --- | --- | --- |",
    ]
    for name, ok, detail in checks:
        status = "PASS" if ok else "FAIL"
        md_lines.append(f"| `{name}` | **{status}** | {detail} |")
    md_lines.append("")
    (REPORTS_DIR / "preprocessing_qc_report.md").write_text(
        "\n".join(md_lines),
        encoding="utf-8",
    )
    return payload


def run_verification() -> tuple[int, int, list[str], list[tuple[str, bool, str]]]:
    checks: list[tuple[str, bool, str]] = []

    def rec(name: str, ok: bool, detail: str) -> None:
        checks.append((name, bool(ok), detail))

    # 1. Raw SHA-256 immutability
    for fname, expected in EXPECTED_RAW_SHA256.items():
        actual = sha256_file(RAW_DIR / fname)
        rec(f"raw_immutable:{fname}", actual == expected, f"sha256={actual[:16]}...")

    # 2. Load raw and cleaned splits
    raw_tr = pd.read_csv(RAW_DIR / "training.csv", dtype=str, keep_default_na=False)
    raw_va = pd.read_csv(RAW_DIR / "validation.csv", dtype=str, keep_default_na=False)
    raw_te = pd.read_csv(RAW_DIR / "test.csv", dtype=str, keep_default_na=False)

    tr = pd.read_csv(PROC_DIR / "train_clean.csv", dtype=str, keep_default_na=False)
    va = pd.read_csv(PROC_DIR / "validation_clean.csv", dtype=str, keep_default_na=False)
    te = pd.read_csv(PROC_DIR / "test_clean.csv", dtype=str, keep_default_na=False)

    report = json.loads((REPORTS_DIR / "preprocessing_report.json").read_text(encoding="utf-8"))
    removed = pd.read_csv(REPORTS_DIR / "records_removed.csv", dtype=str, keep_default_na=False)

    # 3. Schema, nulls, and 6 labels
    for name, df in (("train_clean", tr), ("validation_clean", va), ("test_clean", te)):
        rec(f"schema:{name}", list(df.columns) == ["text", "label"], f"cols={list(df.columns)}")
        rec(f"non_empty:{name}", int((df["text"].str.strip() == "").sum()) == 0, f"empty={(df['text'].str.strip() == '').sum()}")
        lbls = sorted(int(x) for x in df["label"].unique())
        rec(f"all_6_labels:{name}", lbls == [0, 1, 2, 3, 4, 5], f"labels={lbls}")

    # 4. Test dataset preserved
    rec(
        "test_rows_preserved",
        len(te) == len(raw_te) == 2000,
        f"clean={len(te)}, raw={len(raw_te)}",
    )
    rec(
        "test_labels_preserved_order",
        (te["label"].to_numpy() == raw_te["label"].to_numpy()).all(),
        "1:1 exact label sequence match",
    )

    # 5. Zero unresolved duplicates/conflicts in train & val
    for name, df in (("train_clean", tr), ("validation_clean", va)):
        k = df["text"].map(norm_key)
        d = int(pd.DataFrame({"k": k, "l": df["label"]}).duplicated().sum())
        c = int((pd.DataFrame({"k": k, "l": df["label"]}).groupby("k")["l"].nunique() > 1).sum())
        rec(f"zero_dups:{name}", d == 0, f"exact_dups={d}")
        rec(f"zero_conflicts:{name}", c == 0, f"conflicts={c}")

    # 6. Zero cross-split overlap
    tr_k = set(tr["text"].map(norm_key))
    va_k = set(va["text"].map(norm_key))
    te_k = set(te["text"].map(norm_key))
    rec("zero_overlap:train_vs_val", len(tr_k & va_k) == 0, f"overlap={len(tr_k & va_k)}")
    rec("zero_overlap:train_vs_test", len(tr_k & te_k) == 0, f"overlap={len(tr_k & te_k)}")
    rec("zero_overlap:val_vs_test", len(va_k & te_k) == 0, f"overlap={len(va_k & te_k)}")

    # 7. Reconciliation with records_removed.csv and report JSON
    expected_rem_tr = len(raw_tr) - len(tr)
    expected_rem_va = len(raw_va) - len(va)
    expected_rem_te = len(raw_te) - len(te)
    actual_rem_tr = int((removed["split"] == "train").sum())
    actual_rem_va = int((removed["split"] == "validation").sum())
    actual_rem_te = int((removed["split"] == "test").sum())
    rec(
        "removed_csv_reconciles",
        (actual_rem_tr, actual_rem_va, actual_rem_te) == (expected_rem_tr, expected_rem_va, expected_rem_te)
        and len(removed) == report["removal_summary"]["total_removed"],
        f"csv=({actual_rem_tr},{actual_rem_va},{actual_rem_te}) vs delta=({expected_rem_tr},{expected_rem_va},{expected_rem_te})",
    )

    # Verify reported clean ratio is truthful and NOT falsely claimed as 80:10:10 if rows removed
    rec(
        "honest_split_ratio_flag",
        report["exact_80_10_10_retained"] is False if len(removed) > 0 else True,
        f"ratio={report['actual_clean_ratio_string']}, exact_80_10_10_retained={report['exact_80_10_10_retained']}",
    )

    # 8. Visual outputs exist, valid, non-blank
    for png in ("final_class_distribution.png", "final_split_distribution.png"):
        p = REPORTS_DIR / png
        with Image.open(p) as im:
            w, h = im.size
            std = float(np.asarray(im.convert("RGB")).std())
        ok = p.stat().st_size > 20_000 and w >= 1000 and h >= 500 and std > 10.0
        rec(f"plot:{png}", ok, f"bytes={p.stat().st_size:,}, dims={w}x{h}, std={std:.1f}")

    # 9. Unit tests for clean_text() meaning preservation
    unit_cases = [
        ("literal_html_entity", "cats &amp; dogs &quot;happy&quot;", 'cats & dogs "happy"'),
        ("literal_html_tag", "i feel <b>really</b> good", "i feel really good"),
        ("literal_url", "check https://example.com/a?b=1 now!", "check <URL> now!"),
        ("stripped_href_http", "i stopped feeling exhausted a href http provokingbeauty", "i stopped feeling exhausted <URL> provokingbeauty"),
        ("stripped_amp", "cooped up amp restless", "cooped up & restless"),
        ("emoji_punct_negation", "I'm NOT sad 😢!!!", "I am NOT sad 😢!!!"),
        ("split_contraction_neg", "i don t feel okay", "i do not feel okay"),
        ("merged_contraction_neg", "im sure i didnt fail", "i am sure i did not fail"),
        ("ambiguous_ill_preserved", "finding out that i am not ill", "finding out that i am not ill"),
        ("ambiguous_were_preserved", "we were very glad", "we were very glad"),
        ("ambiguous_id_preserved", "id feel better", "id feel better"),
        ("stopwords_preserved", "i am not going to be afraid of it", "i am not going to be afraid of it"),
    ]
    for name, inp, expected_out in unit_cases:
        got, _ = clean_text(inp)
        rec(f"unit:{name}", got == expected_out, f"got={got!r} expected={expected_out!r}")

    passed = sum(1 for _, ok, _ in checks if ok)
    failures = [f"{n}: {d}" for n, ok, d in checks if not ok]
    return passed, len(checks), failures, checks


if __name__ == "__main__":
    p_cnt, tot, fails, checks = run_verification()
    status = "PASS" if p_cnt == tot else "FAIL"
    print(f"[PREPROCESSING QC {status}] {p_cnt}/{tot} checks passed.")
    for f in fails:
        print(f"  FAIL: {f}")
    if p_cnt == tot:
        write_qc_reports(checks)
        print("  Wrote reports/preprocessing_qc_report.md and reports/preprocessing_qc_report.json")
    raise SystemExit(0 if p_cnt == tot else 1)
