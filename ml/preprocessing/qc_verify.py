"""Phase 3: Independent Quality Control Verification for EMOTIS Audit & EDA.

Re-reads the raw CSV files directly, verifies byte-level immutability (SHA-256),
independently recomputes key metrics, checks every exported report/CSV/PNG file,
and writes ``reports/qc_report.json`` and ``reports/qc_report.md``.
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

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "ml" / "data" / "raw"
REPORTS_DIR = REPO_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

# Pre-audit SHA-256 baselines recorded before any scripts were created
BASELINE_SHA256: dict[str, str] = {
    "training.csv": "9AF92BFF5ECF13E767CF61BCCE0C9E05B88CF175F57141B",
    "validation.csv": "2374B76079E0FCBAF98CF139CE8223E2E2BB289BBB163B1",
    "test.csv": "265F29B7BE3D682A8BD137416064256AA7585CDD452C2C4",
}

SPLIT_MAP = {
    "train": "training.csv",
    "validation": "validation.csv",
    "test": "test.csv",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def run_qc() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def record(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail})

    audit = json.loads((REPORTS_DIR / "audit_report.json").read_text(encoding="utf-8"))
    eda = json.loads((REPORTS_DIR / "eda_summary.json").read_text(encoding="utf-8"))

    # 1. Verify raw CSV immutability against baseline hash prefixes & audit hashes
    for split_name, fname in SPLIT_MAP.items():
        current = sha256_file(RAW_DIR / fname)
        recorded = audit["file_integrity"][split_name]["sha256"]
        baseline_prefix = BASELINE_SHA256[fname]
        record(
            f"raw_hash_immutable:{fname}",
            current == recorded and current.startswith(baseline_prefix),
            f"sha256={current[:16]}... matches baseline={baseline_prefix[:16]}... and audit_report",
        )

    # 2. Independently recompute row counts, columns, labels, duplicates, conflicts, overlaps
    raw_dfs: dict[str, pd.DataFrame] = {}
    for split_name, fname in SPLIT_MAP.items():
        df = pd.read_csv(RAW_DIR / fname, dtype=str, keep_default_na=False)
        raw_dfs[split_name] = df

        expected_rows = audit["split_proportions"]["by_split"][split_name]["row_count"]
        record(
            f"row_count:{split_name}",
            len(df) == expected_rows,
            f"actual={len(df)}, reported={expected_rows}",
        )
        expected_cols = audit["file_integrity"][split_name]["header_columns"]
        record(
            f"columns:{split_name}",
            list(df.columns) == expected_cols,
            f"actual={list(df.columns)}, reported={expected_cols}",
        )

        # Verify class counts directly
        reported_counts = audit["class_imbalance"]["per_split"][split_name]["counts"]
        actual_vc = df["label"].value_counts().to_dict()
        mismatches = [
            f"{k}: actual={actual_vc.get(k, -1)} vs reported={v['count']}"
            for k, v in reported_counts.items()
            if actual_vc.get(k, -1) != v["count"]
        ]
        record(
            f"class_counts:{split_name}",
            len(mismatches) == 0,
            "all 6 class counts exact match" if not mismatches else "; ".join(mismatches),
        )

        # Verify within-split exact duplicates & conflicts
        dup_extra = int(df.duplicated(subset=["text", "label"], keep="first").sum())
        rep_dup_extra = audit["duplicates_within_split"][split_name]["exact_row_duplicate_extra_rows"]
        record(
            f"within_split_exact_dups:{split_name}",
            dup_extra == rep_dup_extra,
            f"actual={dup_extra}, reported={rep_dup_extra}",
        )
        conf_cnt = int((df.groupby("text")["label"].nunique() > 1).sum())
        rep_conf = audit["duplicates_within_split"][split_name]["exact_conflicting_unique_texts"]
        record(
            f"within_split_exact_conflicts:{split_name}",
            conf_cnt == rep_conf,
            f"actual={conf_cnt}, reported={rep_conf}",
        )

    # 3. Combined checks & CSV export reconciliation
    combined = pd.concat(
        [df.assign(__split=k, __norm=df["text"].map(norm)) for k, df in raw_dfs.items()],
        ignore_index=True,
    )
    comb_rep = audit["duplicates_and_conflicts_combined"]
    actual_total = len(combined)
    record(
        "combined_total_rows",
        actual_total == comb_rep["total_rows"] == eda["audit_highlights"]["total_raw_rows"],
        f"actual={actual_total}, audit={comb_rep['total_rows']}, eda={eda['audit_highlights']['total_raw_rows']}",
    )

    actual_norm_dup_rows = int(combined.duplicated(subset=["__norm"], keep=False).sum())
    dup_csv = pd.read_csv(REPORTS_DIR / "duplicate_records.csv", dtype=str, keep_default_na=False)
    record(
        "csv_export:duplicate_records.csv",
        len(dup_csv) == actual_norm_dup_rows == comb_rep["normalized_text_duplicate_rows_involved"],
        f"csv_rows={len(dup_csv)}, actual={actual_norm_dup_rows}, reported={comb_rep['normalized_text_duplicate_rows_involved']}",
    )

    norm_conflict_texts = set(combined.groupby("__norm")["label"].nunique().loc[lambda s: s > 1].index)
    actual_norm_conf_rows = int(combined["__norm"].isin(norm_conflict_texts).sum())
    conf_csv = pd.read_csv(REPORTS_DIR / "conflicting_labels.csv", dtype=str, keep_default_na=False)
    record(
        "csv_export:conflicting_labels.csv",
        len(conf_csv) == actual_norm_conf_rows == comb_rep["normalized_conflicting_rows_involved"],
        f"csv_rows={len(conf_csv)}, actual={actual_norm_conf_rows}, reported={comb_rep['normalized_conflicting_rows_involved']}",
    )

    split_presence = combined.groupby("__norm")["__split"].nunique()
    overlap_texts = set(split_presence[split_presence > 1].index)
    actual_ov_rows = int(combined["__norm"].isin(overlap_texts).sum())
    ov_csv = pd.read_csv(REPORTS_DIR / "cross_split_overlap.csv", dtype=str, keep_default_na=False)
    record(
        "csv_export:cross_split_overlap.csv",
        len(ov_csv) == actual_ov_rows == audit["cross_split_overlap"]["total_rows_in_cross_split_overlap_norm"],
        f"csv_rows={len(ov_csv)}, actual={actual_ov_rows}, reported={audit['cross_split_overlap']['total_rows_in_cross_split_overlap_norm']}",
    )

    # 4. Pairwise cross-split exact overlap check
    for a, b in (("train", "validation"), ("train", "test"), ("validation", "test")):
        actual_ov = len(set(raw_dfs[a]["text"]) & set(raw_dfs[b]["text"]))
        rep_ov = audit["cross_split_overlap"]["pairwise"][f"{a}_vs_{b}"]["exact_text_unique_overlap"]
        record(
            f"pairwise_exact_overlap:{a}_vs_{b}",
            actual_ov == rep_ov,
            f"actual={actual_ov}, reported={rep_ov}",
        )

    # 5. Verify training-only word-length stats in EDA match direct recomputation
    tr_wc = raw_dfs["train"]["text"].str.split().str.len()
    eda_wc = eda["length_stats"]["train"]["word_count"]
    record(
        "eda_train_word_count_stats",
        (
            int(tr_wc.min()) == eda_wc["min"]
            and int(tr_wc.max()) == eda_wc["max"]
            and abs(float(tr_wc.mean()) - eda_wc["mean"]) < 0.02
            and float(tr_wc.median()) == eda_wc["median"]
        ),
        f"actual=(min={tr_wc.min()}, med={tr_wc.median():.0f}, mean={tr_wc.mean():.2f}, max={tr_wc.max()}) vs eda={eda_wc}",
    )

    # 6. Verify every generated PNG figure exists, is non-trivial, valid, and non-blank
    for fig_meta in eda["figures"]:
        fpath = FIGURES_DIR / fig_meta["file_name"]
        if not fpath.exists():
            record(f"figure:{fig_meta['file_name']}", False, "file missing")
            continue
        size = fpath.stat().st_size
        with Image.open(fpath) as im:
            w, h = im.size
            arr = np.asarray(im.convert("RGB"))
            std_val = float(arr.std())
        ok = size > 15_000 and w >= 800 and h >= 500 and std_val > 10.0
        record(
            f"figure:{fig_meta['file_name']}",
            ok,
            f"size={size:,}B, dims={w}x{h}, pixel_std={std_val:.1f}",
        )

    # 7. Verify markdown reports exist and contain no NaN/TODO/TBD placeholders
    for md_name in ("audit_report.md", "eda_report.md"):
        md_path = REPORTS_DIR / md_name
        text = md_path.read_text(encoding="utf-8") if md_path.exists() else ""
        has_bad = bool(re.search(r"\b(?:TODO|TBD|NaN|PLACEHOLDER)\b", text))
        record(
            f"markdown:{md_name}",
            md_path.exists() and len(text) > 500 and not has_bad,
            f"bytes={len(text.encode('utf-8')):,}, bad_tokens={has_bad}",
        )

    passed_count = sum(1 for c in checks if c["passed"])
    total_count = len(checks)
    all_passed = passed_count == total_count

    qc_result: dict[str, Any] = {
        "project": "EMOTIS — SMS Emotion Analyzer",
        "phase": "Phase 3 — Quality Control Verification",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "overall_status": "PASS" if all_passed else "FAIL",
        "checks_passed": passed_count,
        "checks_total": total_count,
        "checks": checks,
    }

    (REPORTS_DIR / "qc_report.json").write_text(json.dumps(qc_result, indent=2), encoding="utf-8")

    md_lines = [
        "# EMOTIS — Phase 3: Quality Control Verification Report",
        "",
        f"> Generated: `{qc_result['generated_at_utc']}`  ",
        f"> Overall Status: **`{qc_result['overall_status']}`** (`{passed_count}/{total_count}` checks passed)",
        "",
        "| Check | Status | Detail |",
        "| --- | --- | --- |",
    ]
    for c in checks:
        status = "PASS" if c["passed"] else "FAIL"
        md_lines.append(f"| `{c['check']}` | **{status}** | {c['detail']} |")
    (REPORTS_DIR / "qc_report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return qc_result


if __name__ == "__main__":
    res = run_qc()
    print(f"[QC {res['overall_status']}] {res['checks_passed']}/{res['checks_total']} checks passed.")
    for chk in res["checks"]:
        if not chk["passed"]:
            print(f"  FAIL: {chk['check']} -> {chk['detail']}")
    raise SystemExit(0 if res["overall_status"] == "PASS" else 1)
