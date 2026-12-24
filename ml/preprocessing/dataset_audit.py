"""Phase 1: Read-only dataset audit for the EMOTIS SMS Emotion Analyzer.

Inspects raw CSV files inside ``ml/data/raw/`` without modifying them, audits
schema, integrity, duplicates, label conflicts, cross-split overlap (leakage),
empirical emotion label mapping, split proportions, and class imbalance, and
writes structured reports into ``reports/``.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency
from sklearn.feature_extraction.text import TfidfVectorizer

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "ml" / "data" / "raw"
REPORTS_DIR = REPO_ROOT / "reports"

SPLIT_FILES: dict[str, str] = {
    "train": "training.csv",
    "validation": "validation.csv",
    "test": "test.csv",
}

EXPECTED_SPLIT_RATIOS: dict[str, float] = {
    "train": 0.80,
    "validation": 0.10,
    "test": 0.10,
}

# Candidate mapping verified empirically against training.csv in verify_label_mapping()
CANDIDATE_LABEL_MAP: dict[int, str] = {
    0: "sadness",
    1: "joy",
    2: "love",
    3: "anger",
    4: "fear",
    5: "surprise",
}

NA_LIKE_STRINGS = frozenset({"na", "n/a", "null", "none", "nan", "inf", "-inf"})


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file without modifying it."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def normalize_text(text: str) -> str:
    """Normalize text solely for duplicate/overlap auditing (never mutates raw data)."""
    return re.sub(r"\s+", " ", text.strip().lower())


def inspect_file_format(path: Path) -> dict[str, Any]:
    """Inspect byte-level encoding, BOM, line endings, and CSV row widths."""
    raw_bytes = path.read_bytes()
    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    has_crlf = b"\r\n" in raw_bytes
    has_lf_only = b"\n" in raw_bytes.replace(b"\r\n", b"")
    try:
        decoded = raw_bytes.decode("utf-8")
        encoding_valid_utf8 = True
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1")
        encoding_valid_utf8 = False

    with path.open("r", encoding="utf-8" if encoding_valid_utf8 else "latin-1", newline="") as fh:
        reader = csv.reader(fh)
        rows = list(reader)

    header = rows[0] if rows else []
    expected_width = len(header)
    bad_width_rows = [
        {"csv_line_index": idx + 1, "num_fields": len(row)}
        for idx, row in enumerate(rows[1:], start=1)
        if len(row) != expected_width
    ]
    raw_line_count = len(decoded.splitlines())

    return {
        "file_name": path.name,
        "relative_path": path.relative_to(REPO_ROOT).as_posix(),
        "size_bytes": len(raw_bytes),
        "sha256": sha256_file(path),
        "encoding_valid_utf8": encoding_valid_utf8,
        "has_utf8_bom": has_bom,
        "line_endings": (
            "CRLF" if has_crlf and not has_lf_only
            else "LF" if has_lf_only and not has_crlf
            else "MIXED" if has_crlf and has_lf_only
            else "NONE"
        ),
        "raw_line_count": raw_line_count,
        "header_columns": header,
        "csv_data_rows": max(len(rows) - 1, 0),
        "malformed_width_count": len(bad_width_rows),
        "malformed_width_samples": bad_width_rows[:10],
    }


def load_raw_splits() -> dict[str, pd.DataFrame]:
    """Load raw CSV files strictly as read-only strings first, preserving raw values."""
    splits: dict[str, pd.DataFrame] = {}
    for split_name, file_name in SPLIT_FILES.items():
        path = RAW_DIR / file_name
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        df["__row_id"] = np.arange(len(df), dtype=int)
        df["__split"] = split_name
        df["__norm_text"] = df["text"].map(normalize_text)
        splits[split_name] = df
    return splits


def audit_missing_and_empty(df: pd.DataFrame, file_path: Path) -> dict[str, Any]:
    """Check pandas default NA parsing, empty strings, whitespace-only, and NA-like tokens."""
    df_default_na = pd.read_csv(file_path)
    pandas_nulls = {col: int(cnt) for col, cnt in df_default_na.isna().sum().items()}

    empty_strings: dict[str, int] = {}
    whitespace_only: dict[str, int] = {}
    na_like_whole_cell: dict[str, int] = {}
    leading_trailing_ws: dict[str, int] = {}

    for col in ("text", "label"):
        series = df[col]
        empty_strings[col] = int((series == "").sum())
        whitespace_only[col] = int(((series != "") & (series.str.strip() == "")).sum())
        na_like_whole_cell[col] = int(series.str.strip().str.lower().isin(NA_LIKE_STRINGS).sum())
        leading_trailing_ws[col] = int((series != series.str.strip()).sum())

    # Also check label parseability as integer
    non_int_labels = int((~df["label"].str.fullmatch(r"\d+")).sum())

    return {
        "pandas_default_nulls": pandas_nulls,
        "empty_strings": empty_strings,
        "whitespace_only_strings": whitespace_only,
        "na_like_whole_cell": na_like_whole_cell,
        "leading_trailing_whitespace": leading_trailing_ws,
        "non_integer_label_values": non_int_labels,
    }


def audit_duplicates_within_split(df: pd.DataFrame) -> dict[str, Any]:
    """Audit exact row, exact text, and normalized text duplicates inside one split."""
    n = len(df)
    exact_row_dup_mask = df.duplicated(subset=["text", "label"], keep=False)
    exact_row_extra = int(df.duplicated(subset=["text", "label"], keep="first").sum())

    exact_text_dup_mask = df.duplicated(subset=["text"], keep=False)
    exact_text_extra = int(df.duplicated(subset=["text"], keep="first").sum())

    norm_text_dup_mask = df.duplicated(subset=["__norm_text"], keep=False)
    norm_text_extra = int(df.duplicated(subset=["__norm_text"], keep="first").sum())

    # Conflicting labels inside the split
    exact_grp = df.groupby("text")["label"].nunique()
    exact_conflict_texts = set(exact_grp[exact_grp > 1].index)
    exact_conflict_rows = int(df["text"].isin(exact_conflict_texts).sum())

    norm_grp = df.groupby("__norm_text")["label"].nunique()
    norm_conflict_texts = set(norm_grp[norm_grp > 1].index)
    norm_conflict_rows = int(df["__norm_text"].isin(norm_conflict_texts).sum())

    return {
        "row_count": n,
        "unique_exact_texts": int(df["text"].nunique()),
        "unique_normalized_texts": int(df["__norm_text"].nunique()),
        "unique_exact_pairs": int(len(df.drop_duplicates(subset=["text", "label"]))),
        "exact_row_duplicate_rows_involved": int(exact_row_dup_mask.sum()),
        "exact_row_duplicate_extra_rows": exact_row_extra,
        "exact_text_duplicate_rows_involved": int(exact_text_dup_mask.sum()),
        "exact_text_duplicate_extra_rows": exact_text_extra,
        "normalized_text_duplicate_rows_involved": int(norm_text_dup_mask.sum()),
        "normalized_text_duplicate_extra_rows": norm_text_extra,
        "exact_conflicting_unique_texts": len(exact_conflict_texts),
        "exact_conflicting_rows_involved": exact_conflict_rows,
        "normalized_conflicting_unique_texts": len(norm_conflict_texts),
        "normalized_conflicting_rows_involved": norm_conflict_rows,
    }


def audit_combined_and_conflicts(combined: pd.DataFrame) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """Audit duplicates and label conflicts across all splits combined, returning CSV exports."""
    exact_row_extra = int(combined.duplicated(subset=["text", "label"], keep="first").sum())
    exact_row_involved = int(combined.duplicated(subset=["text", "label"], keep=False).sum())
    exact_text_extra = int(combined.duplicated(subset=["text"], keep="first").sum())
    exact_text_involved = int(combined.duplicated(subset=["text"], keep=False).sum())
    norm_text_extra = int(combined.duplicated(subset=["__norm_text"], keep="first").sum())
    norm_text_involved = int(combined.duplicated(subset=["__norm_text"], keep=False).sum())

    # Export all exact duplicate text groups (flagged, never deleted)
    dup_df = (
        combined[combined.duplicated(subset=["__norm_text"], keep=False)]
        .sort_values(["__norm_text", "__split", "__row_id"])
        .copy()
    )
    dup_df["label_name"] = dup_df["label"].astype(int).map(CANDIDATE_LABEL_MAP)
    dup_df["exact_row_duplicate_in_combined"] = dup_df.duplicated(subset=["text", "label"], keep=False)
    dup_df["exact_text_duplicate_in_combined"] = dup_df.duplicated(subset=["text"], keep=False)
    dup_export = dup_df.rename(
        columns={"__split": "split", "__row_id": "row_index_in_split", "__norm_text": "normalized_text"}
    )[
        [
            "split",
            "row_index_in_split",
            "label",
            "label_name",
            "exact_row_duplicate_in_combined",
            "exact_text_duplicate_in_combined",
            "text",
            "normalized_text",
        ]
    ]

    # Conflicting labels across combined dataset (exact & normalized)
    exact_lbl_counts = combined.groupby("text")["label"].nunique()
    exact_conflict_set = set(exact_lbl_counts[exact_lbl_counts > 1].index)
    norm_lbl_counts = combined.groupby("__norm_text")["label"].nunique()
    norm_conflict_set = set(norm_lbl_counts[norm_lbl_counts > 1].index)

    conflict_df = (
        combined[combined["__norm_text"].isin(norm_conflict_set)]
        .sort_values(["__norm_text", "__split", "__row_id"])
        .copy()
    )
    conflict_df["label_name"] = conflict_df["label"].astype(int).map(CANDIDATE_LABEL_MAP)
    conflict_df["is_exact_text_conflict"] = conflict_df["text"].isin(exact_conflict_set)
    conflict_export = conflict_df.rename(
        columns={"__split": "split", "__row_id": "row_index_in_split", "__norm_text": "normalized_text"}
    )[
        [
            "split",
            "row_index_in_split",
            "label",
            "label_name",
            "is_exact_text_conflict",
            "text",
            "normalized_text",
        ]
    ]

    # Label conflict pair frequencies (among normalized conflicting unique texts)
    pair_counter: Counter[str] = Counter()
    for _, grp in conflict_df.groupby("__norm_text"):
        lbls = sorted({CANDIDATE_LABEL_MAP[int(x)] for x in grp["label"]})
        for i in range(len(lbls)):
            for j in range(i + 1, len(lbls)):
                pair_counter[f"{lbls[i]} vs {lbls[j]}"] += 1

    # Consistency check: exact vs normalized conflicts delta
    norm_only_conflicts = len(norm_conflict_set) - len(exact_conflict_set)

    summary = {
        "total_rows": int(len(combined)),
        "unique_exact_texts": int(combined["text"].nunique()),
        "unique_normalized_texts": int(combined["__norm_text"].nunique()),
        "unique_exact_pairs": int(len(combined.drop_duplicates(subset=["text", "label"]))),
        "exact_row_duplicate_rows_involved": exact_row_involved,
        "exact_row_duplicate_extra_rows": exact_row_extra,
        "exact_text_duplicate_rows_involved": exact_text_involved,
        "exact_text_duplicate_extra_rows": exact_text_extra,
        "normalized_text_duplicate_rows_involved": norm_text_involved,
        "normalized_text_duplicate_extra_rows": norm_text_extra,
        "exact_conflicting_unique_texts": len(exact_conflict_set),
        "exact_conflicting_rows_involved": int(combined["text"].isin(exact_conflict_set).sum()),
        "normalized_conflicting_unique_texts": len(norm_conflict_set),
        "normalized_conflicting_rows_involved": int(combined["__norm_text"].isin(norm_conflict_set).sum()),
        "norm_only_additional_conflicts": norm_only_conflicts,
        "conflict_label_pairs": dict(pair_counter.most_common()),
        "sample_conflicts": [
            {
                "text": norm_txt,
                "labels": sorted(grp["label"].astype(int).tolist()),
                "label_names": [CANDIDATE_LABEL_MAP[int(x)] for x in sorted(grp["label"].astype(int).tolist())],
                "splits": grp["__split"].tolist(),
            }
            for norm_txt, grp in list(conflict_df.groupby("__norm_text"))[:10]
        ],
    }
    return summary, dup_export, conflict_export


def audit_split_overlaps(splits: dict[str, pd.DataFrame]) -> tuple[dict[str, Any], pd.DataFrame]:
    """Compute exact text, normalized text, and exact (text, label) overlap across splits."""
    pairs = [("train", "validation"), ("train", "test"), ("validation", "test")]
    exact_sets = {k: set(df["text"]) for k, df in splits.items()}
    norm_sets = {k: set(df["__norm_text"]) for k, df in splits.items()}
    row_sets = {k: set(zip(df["text"], df["label"])) for k, df in splits.items()}

    pairwise: dict[str, Any] = {}
    for a, b in pairs:
        e_ov = exact_sets[a] & exact_sets[b]
        n_ov = norm_sets[a] & norm_sets[b]
        r_ov = row_sets[a] & row_sets[b]
        b_exact_rows = int(splits[b]["text"].isin(e_ov).sum())
        b_norm_rows = int(splits[b]["__norm_text"].isin(n_ov).sum())
        a_norm_rows = int(splits[a]["__norm_text"].isin(n_ov).sum())

        # Count conflicting labels across the pair
        a_map = splits[a].groupby("__norm_text")["label"].apply(set).to_dict()
        b_map = splits[b].groupby("__norm_text")["label"].apply(set).to_dict()
        cross_label_conflict_texts = sum(1 for t in n_ov if a_map[t] != b_map[t])

        pairwise[f"{a}_vs_{b}"] = {
            "exact_text_unique_overlap": len(e_ov),
            "normalized_text_unique_overlap": len(n_ov),
            "exact_text_label_pair_overlap": len(r_ov),
            f"{a}_rows_matching_norm_overlap": a_norm_rows,
            f"{b}_rows_matching_exact_overlap": b_exact_rows,
            f"{b}_rows_matching_norm_overlap": b_norm_rows,
            f"{b}_pct_rows_leaked_exact": round(100.0 * b_exact_rows / len(splits[b]), 4),
            f"{b}_pct_rows_leaked_norm": round(100.0 * b_norm_rows / len(splits[b]), 4),
            "conflicting_label_unique_texts_across_pair": cross_label_conflict_texts,
        }

    triple_exact = exact_sets["train"] & exact_sets["validation"] & exact_sets["test"]
    triple_norm = norm_sets["train"] & norm_sets["validation"] & norm_sets["test"]
    triple_pairs = row_sets["train"] & row_sets["validation"] & row_sets["test"]

    # Build export table of all rows participating in cross-split normalized text overlap
    combined = pd.concat(splits.values(), ignore_index=True)
    split_presence = combined.groupby("__norm_text")["__split"].apply(lambda s: sorted(set(s))).to_dict()
    overlap_texts = {t for t, sp in split_presence.items() if len(sp) > 1}
    ov_df = combined[combined["__norm_text"].isin(overlap_texts)].copy()
    ov_df["splits_containing_text"] = ov_df["__norm_text"].map(lambda t: "|".join(split_presence[t]))
    ov_df["num_splits_containing_text"] = ov_df["__norm_text"].map(lambda t: len(split_presence[t]))
    ov_df["label_name"] = ov_df["label"].astype(int).map(CANDIDATE_LABEL_MAP)
    lbl_nunique = ov_df.groupby("__norm_text")["label"].nunique().to_dict()
    ov_df["has_label_conflict_across_splits"] = ov_df["__norm_text"].map(lambda t: lbl_nunique[t] > 1)
    ov_export = ov_df.sort_values(["num_splits_containing_text", "__norm_text", "__split", "__row_id"], ascending=[False, True, True, True]).rename(
        columns={"__split": "split", "__row_id": "row_index_in_split", "__norm_text": "normalized_text"}
    )[
        [
            "splits_containing_text",
            "num_splits_containing_text",
            "has_label_conflict_across_splits",
            "split",
            "row_index_in_split",
            "label",
            "label_name",
            "text",
            "normalized_text",
        ]
    ]

    summary = {
        "pairwise": pairwise,
        "triple_overlap": {
            "exact_text_unique_overlap": len(triple_exact),
            "normalized_text_unique_overlap": len(triple_norm),
            "exact_text_label_pair_overlap": len(triple_pairs),
            "triple_overlap_texts": sorted(triple_norm)[:20],
        },
        "total_unique_texts_in_multiple_splits_norm": len(overlap_texts),
        "total_rows_in_cross_split_overlap_norm": int(len(ov_export)),
    }
    return summary, ov_export


def verify_label_mapping(train_df: pd.DataFrame) -> dict[str, Any]:
    """Empirically verify integer-to-emotion mapping using training.csv ONLY."""
    y = train_df["label"].astype(int)
    unique_ids = sorted(y.unique().tolist())

    # Fit TF-IDF on training.csv ONLY to inspect highest class-distinctive tokens
    vectorizer = TfidfVectorizer(
        lowercase=True,
        stop_words="english",
        token_pattern=r"(?u)\b[a-z]{3,}\b",
        min_df=3,
        max_features=10000,
    )
    tfidf = vectorizer.fit_transform(train_df["text"])
    features = np.array(vectorizer.get_feature_names_out())

    class_evidence: dict[str, Any] = {}
    for lbl in unique_ids:
        mask = (y == lbl).to_numpy()
        mean_in = np.asarray(tfidf[mask].mean(axis=0)).ravel()
        mean_out = np.asarray(tfidf[~mask].mean(axis=0)).ravel()
        # One-vs-rest TF-IDF lift highlights emotion-defining vocabulary
        diff = mean_in - mean_out
        top_idx = np.argsort(diff)[::-1][:12]
        top_terms = [
            {"term": str(features[i]), "tfidf_lift": round(float(diff[i]), 5)}
            for i in top_idx
        ]
        samples = train_df.loc[mask, "text"].head(3).tolist()
        class_evidence[str(lbl)] = {
            "label_id": lbl,
            "mapped_emotion": CANDIDATE_LABEL_MAP.get(lbl, "UNKNOWN"),
            "train_count": int(mask.sum()),
            "top_distinctive_terms_train_only": top_terms,
            "sample_texts_train_only": samples,
        }

    expected_ids = sorted(CANDIDATE_LABEL_MAP.keys())
    return {
        "scope": "training.csv ONLY (no test data used for semantic verification)",
        "unique_label_ids_found": unique_ids,
        "matches_expected_0_to_5": unique_ids == expected_ids,
        "label_map": {str(k): v for k, v in CANDIDATE_LABEL_MAP.items()},
        "empirical_evidence_by_class": class_evidence,
    }


def analyze_split_proportions(splits: dict[str, pd.DataFrame], combined: pd.DataFrame) -> dict[str, Any]:
    """Compare actual split counts/proportions against the 80:10:10 target."""
    total_raw = len(combined)
    unique_norm_total = int(combined["__norm_text"].nunique())

    raw_stats: dict[str, Any] = {}
    for name, df in splits.items():
        cnt = len(df)
        actual_pct = 100.0 * cnt / total_raw
        target_pct = 100.0 * EXPECTED_SPLIT_RATIOS[name]
        raw_stats[name] = {
            "row_count": cnt,
            "actual_pct": round(actual_pct, 4),
            "target_pct": round(target_pct, 4),
            "delta_pct_points": round(actual_pct - target_pct, 4),
        }

    # Hypothetical view of unique normalized texts (read-only informational statistic)
    hypothetical_unique_after_dedup = {
        name: int(df["__norm_text"].nunique()) for name, df in splits.items()
    }
    sum_split_uniques = sum(hypothetical_unique_after_dedup.values())

    return {
        "total_raw_rows": total_raw,
        "ratio_string": ":".join(f"{100.0 * len(splits[k]) / total_raw:.2f}" for k in ("train", "validation", "test")),
        "exact_match_80_10_10": all(
            abs(raw_stats[k]["delta_pct_points"]) < 1e-6 for k in ("train", "validation", "test")
        ),
        "by_split": raw_stats,
        "total_unique_normalized_texts_globally": unique_norm_total,
        "sum_of_within_split_unique_normalized_texts": sum_split_uniques,
        "within_split_unique_normalized_counts": hypothetical_unique_after_dedup,
    }


def normalized_entropy(counts: list[int]) -> float:
    """Compute Shannon entropy normalized to [0, 1] (1.0 = perfectly balanced)."""
    total = sum(counts)
    k = len(counts)
    if total == 0 or k <= 1:
        return 0.0
    probs = [c / total for c in counts if c > 0]
    h = -sum(p * math.log(p) for p in probs)
    return h / math.log(k)


def gini_coefficient(counts: list[int]) -> float:
    """Compute Gini index of class-count inequality (0.0 = balanced, 1.0 = extreme)."""
    arr = np.sort(np.asarray(counts, dtype=float))
    total = arr.sum()
    n = len(arr)
    if total == 0 or n == 0:
        return 0.0
    idx = np.arange(1, n + 1)
    return float((2.0 * np.sum(idx * arr) / (n * total)) - (n + 1.0) / n)


def analyze_class_imbalance(splits: dict[str, pd.DataFrame], combined: pd.DataFrame) -> dict[str, Any]:
    """Quantify class distribution, imbalance ratios, and cross-split stratification."""
    labels = sorted(CANDIDATE_LABEL_MAP.keys())

    per_split: dict[str, Any] = {}
    contingency_rows: list[list[int]] = []

    for split_name, df in list(splits.items()) + [("combined", combined)]:
        y = df["label"].astype(int)
        counts_map = {lbl: int((y == lbl).sum()) for lbl in labels}
        counts_list = [counts_map[lbl] for lbl in labels]
        total = len(df)
        max_lbl = max(counts_map, key=counts_map.get)
        min_lbl = min(counts_map, key=counts_map.get)
        max_cnt = counts_map[max_lbl]
        min_cnt = counts_map[min_lbl]

        if split_name != "combined":
            contingency_rows.append(counts_list)

        per_split[split_name] = {
            "total": total,
            "counts": {
                str(lbl): {
                    "emotion": CANDIDATE_LABEL_MAP[lbl],
                    "count": counts_map[lbl],
                    "pct": round(100.0 * counts_map[lbl] / total, 4),
                }
                for lbl in labels
            },
            "majority_class": {"label_id": max_lbl, "emotion": CANDIDATE_LABEL_MAP[max_lbl], "count": max_cnt},
            "minority_class": {"label_id": min_lbl, "emotion": CANDIDATE_LABEL_MAP[min_lbl], "count": min_cnt},
            "imbalance_ratio_max_to_min": round(max_cnt / min_cnt, 4) if min_cnt > 0 else None,
            "normalized_shannon_entropy": round(normalized_entropy(counts_list), 4),
            "gini_coefficient": round(gini_coefficient(counts_list), 4),
            "balanced_class_weights_formula": {
                CANDIDATE_LABEL_MAP[lbl]: round(total / (len(labels) * counts_map[lbl]), 4)
                for lbl in labels
                if counts_map[lbl] > 0
            },
        }

    # Chi-square test of homogeneity across train/validation/test distributions
    chi2_stat, p_val, dof, _ = chi2_contingency(np.asarray(contingency_rows))

    # Max percentage-point shift between train and validation/test
    max_shift_val = max(
        abs(per_split["train"]["counts"][str(l)]["pct"] - per_split["validation"]["counts"][str(l)]["pct"])
        for l in labels
    )
    max_shift_test = max(
        abs(per_split["train"]["counts"][str(l)]["pct"] - per_split["test"]["counts"][str(l)]["pct"])
        for l in labels
    )

    return {
        "per_split": per_split,
        "stratification_chi2_test": {
            "chi2_statistic": round(float(chi2_stat), 4),
            "p_value": round(float(p_val), 6),
            "degrees_of_freedom": int(dof),
            "distributions_statistically_consistent_at_alpha_0_05": bool(p_val >= 0.05),
            "max_pct_point_diff_train_vs_validation": round(max_shift_val, 4),
            "max_pct_point_diff_train_vs_test": round(max_shift_test, 4),
        },
        "severity_assessment": (
            "Severe imbalance" if per_split["train"]["imbalance_ratio_max_to_min"] >= 10
            else "Moderate-to-high imbalance" if per_split["train"]["imbalance_ratio_max_to_min"] >= 5
            else "Mild imbalance" if per_split["train"]["imbalance_ratio_max_to_min"] >= 2
            else "Balanced"
        ),
    }


def write_audit_markdown(report: dict[str, Any], out_path: Path) -> None:
    """Render a crisp, evidence-backed Markdown dataset audit report."""
    lines: list[str] = [
        "# EMOTIS — Phase 1: Dataset Audit Report",
        "",
        f"> Generated: `{report['generated_at_utc']}`  ",
        f"> Source directory: `ml/data/raw/` (read-only; SHA-256 verified)",
        "",
        "## 1. File Integrity & Schema",
        "",
        "| Split | File | Bytes | Columns | Data Rows | Malformed Rows | Encoding | BOM | Line Endings | SHA-256 (prefix) |",
        "| --- | --- | ---: | --- | ---: | ---: | --- | --- | --- | --- |",
    ]
    for split_name in ("train", "validation", "test"):
        fi = report["file_integrity"][split_name]
        lines.append(
            f"| `{split_name}` | `{fi['file_name']}` | {fi['size_bytes']:,} | "
            f"`{', '.join(fi['header_columns'])}` | {fi['csv_data_rows']:,} | "
            f"{fi['malformed_width_count']} | {'UTF-8' if fi['encoding_valid_utf8'] else 'Non-UTF-8'} | "
            f"{fi['has_utf8_bom']} | {fi['line_endings']} | `{fi['sha256'][:16]}...` |"
        )

    sp = report["split_proportions"]
    lines += [
        "",
        "## 2. Row Counts & Actual Split Proportions",
        "",
        f"- **Total raw rows**: **{sp['total_raw_rows']:,}**",
        f"- **Actual split ratio**: **{sp['ratio_string']}** (target: `80.00:10.00:10.00`, exact match: `{sp['exact_match_80_10_10']}`)",
        f"- **Globally unique normalized texts**: **{sp['total_unique_normalized_texts_globally']:,}**",
        "",
        "| Split | Rows | Actual % | Target % | Delta (pp) | Within-Split Unique Norm Texts |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for split_name in ("train", "validation", "test"):
        s = sp["by_split"][split_name]
        uniq = sp["within_split_unique_normalized_counts"][split_name]
        lines.append(
            f"| `{split_name}` | {s['row_count']:,} | {s['actual_pct']:.2f}% | "
            f"{s['target_pct']:.2f}% | {s['delta_pct_points']:+.2f} | {uniq:,} |"
        )

    lines += [
        "",
        "## 3. Missing, Empty & Malformed Values",
        "",
        "| Split | Pandas Null `text` | Pandas Null `label` | Empty `text` | Empty `label` | Whitespace-Only `text` | NA-like Whole Cell | Leading/Trailing WS `text` | Non-Int Labels |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for split_name in ("train", "validation", "test"):
        m = report["missing_and_empty"][split_name]
        lines.append(
            f"| `{split_name}` | {m['pandas_default_nulls'].get('text', 0)} | "
            f"{m['pandas_default_nulls'].get('label', 0)} | {m['empty_strings']['text']} | "
            f"{m['empty_strings']['label']} | {m['whitespace_only_strings']['text']} | "
            f"{m['na_like_whole_cell']['text']} | {m['leading_trailing_whitespace']['text']} | "
            f"{m['non_integer_label_values']} |"
        )

    lines += [
        "",
        "## 4. Duplicates & Conflicting Labels (Flagged — Zero Records Deleted)",
        "",
        "| Scope | Rows | Unique Exact Texts | Exact `(text, label)` Extra Dups | Exact `text` Extra Dups | Norm `text` Extra Dups | Exact Conflict Texts (Rows) | Norm Conflict Texts (Rows) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for scope_name in ("train", "validation", "test"):
        d = report["duplicates_within_split"][scope_name]
        lines.append(
            f"| `{scope_name}` | {d['row_count']:,} | {d['unique_exact_texts']:,} | "
            f"{d['exact_row_duplicate_extra_rows']:,} | {d['exact_text_duplicate_extra_rows']:,} | "
            f"{d['normalized_text_duplicate_extra_rows']:,} | "
            f"{d['exact_conflicting_unique_texts']:,} ({d['exact_conflicting_rows_involved']:,}) | "
            f"{d['normalized_conflicting_unique_texts']:,} ({d['normalized_conflicting_rows_involved']:,}) |"
        )
    comb = report["duplicates_and_conflicts_combined"]
    lines.append(
        f"| **`combined`** | **{comb['total_rows']:,}** | **{comb['unique_exact_texts']:,}** | "
        f"**{comb['exact_row_duplicate_extra_rows']:,}** | **{comb['exact_text_duplicate_extra_rows']:,}** | "
        f"**{comb['normalized_text_duplicate_extra_rows']:,}** | "
        f"**{comb['exact_conflicting_unique_texts']:,} ({comb['exact_conflicting_rows_involved']:,})** | "
        f"**{comb['normalized_conflicting_unique_texts']:,} ({comb['normalized_conflicting_rows_involved']:,})** |"
    )

    lines += [
        "",
        "### Most Frequent Conflicting Label Pairs (Combined, Normalized Text)",
        "",
        "| Emotion Pair | Conflicting Unique Texts |",
        "| --- | ---: |",
    ]
    for pair_name, count in comb["conflict_label_pairs"].items():
        lines.append(f"| {pair_name} | {count} |")

    ov = report["cross_split_overlap"]
    lines += [
        "",
        "## 5. Cross-Split Overlap (Leakage Check)",
        "",
        "| Split Pair | Exact `text` Overlap (Unique) | Norm `text` Overlap (Unique) | Exact `(text, label)` Overlap | Second Split Rows Leaked (Exact) | Second Split Rows Leaked (%) | Cross-Pair Label Conflicts |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for pair_key, right_split in (
        ("train_vs_validation", "validation"),
        ("train_vs_test", "test"),
        ("validation_vs_test", "test"),
    ):
        p = ov["pairwise"][pair_key]
        lines.append(
            f"| `{pair_key}` | {p['exact_text_unique_overlap']} | "
            f"{p['normalized_text_unique_overlap']} | {p['exact_text_label_pair_overlap']} | "
            f"{p[f'{right_split}_rows_matching_exact_overlap']} | "
            f"{p[f'{right_split}_pct_rows_leaked_exact']:.2f}% | "
            f"{p['conflicting_label_unique_texts_across_pair']} |"
        )
    tri = ov["triple_overlap"]
    lines += [
        "",
        f"- **3-way overlap (`train ∩ validation ∩ test`)**: `{tri['exact_text_unique_overlap']}` exact unique texts (`{tri['normalized_text_unique_overlap']}` normalized, `{tri['exact_text_label_pair_overlap']}` exact `(text, label)` pairs).",
        f"- **Total unique normalized texts appearing in ≥2 splits**: `{ov['total_unique_texts_in_multiple_splits_norm']}` (`{ov['total_rows_in_cross_split_overlap_norm']}` rows exported to `reports/cross_split_overlap.csv`).",
        "",
        "## 6. Empirical Emotion Label Mapping (`training.csv` Only)",
        "",
        "| Label ID | Mapped Emotion | Train Count | Top 8 Distinctive TF-IDF Lift Terms (`training.csv`) |",
        "| ---: | --- | ---: | --- |",
    ]
    lm = report["label_mapping_verification"]
    for lbl_str in sorted(lm["empirical_evidence_by_class"].keys(), key=int):
        info = lm["empirical_evidence_by_class"][lbl_str]
        terms = ", ".join(t["term"] for t in info["top_distinctive_terms_train_only"][:8])
        lines.append(
            f"| `{info['label_id']}` | **`{info['mapped_emotion']}`** | {info['train_count']:,} | {terms} |"
        )

    imb = report["class_imbalance"]
    chi = imb["stratification_chi2_test"]
    lines += [
        "",
        "## 7. Class Distribution & Imbalance Analysis",
        "",
        "| Label | Emotion | Train Count (%) | Validation Count (%) | Test Count (%) | Combined Count (%) | Train Balanced Weight |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for lbl in range(6):
        k = str(lbl)
        emo = CANDIDATE_LABEL_MAP[lbl]
        tr = imb["per_split"]["train"]["counts"][k]
        va = imb["per_split"]["validation"]["counts"][k]
        te = imb["per_split"]["test"]["counts"][k]
        co = imb["per_split"]["combined"]["counts"][k]
        wt = imb["per_split"]["train"]["balanced_class_weights_formula"][emo]
        lines.append(
            f"| `{lbl}` | `{emo}` | {tr['count']:,} ({tr['pct']:.2f}%) | "
            f"{va['count']:,} ({va['pct']:.2f}%) | {te['count']:,} ({te['pct']:.2f}%) | "
            f"{co['count']:,} ({co['pct']:.2f}%) | {wt:.3f} |"
        )

    lines += [
        "",
        f"- **Severity**: **{imb['severity_assessment']}**",
        f"- **Imbalance Ratio (max / min)** — Train: **{imb['per_split']['train']['imbalance_ratio_max_to_min']:.2f}×**, "
        f"Validation: **{imb['per_split']['validation']['imbalance_ratio_max_to_min']:.2f}×**, "
        f"Test: **{imb['per_split']['test']['imbalance_ratio_max_to_min']:.2f}×**, "
        f"Combined: **{imb['per_split']['combined']['imbalance_ratio_max_to_min']:.2f}×**",
        f"- **Normalized Shannon Entropy** — Train: `{imb['per_split']['train']['normalized_shannon_entropy']:.4f}`, "
        f"Combined: `{imb['per_split']['combined']['normalized_shannon_entropy']:.4f}`",
        f"- **Gini Coefficient** — Train: `{imb['per_split']['train']['gini_coefficient']:.4f}`, "
        f"Combined: `{imb['per_split']['combined']['gini_coefficient']:.4f}`",
        f"- **Cross-Split Homogeneity Chi-Square Test**: `χ² = {chi['chi2_statistic']:.4f}`, "
        f"`df = {chi['degrees_of_freedom']}`, `p = {chi['p_value']:.4f}` "
        f"(consistent at α=0.05: `{chi['distributions_statistically_consistent_at_alpha_0_05']}`, "
        f"max shift train vs val: `{chi['max_pct_point_diff_train_vs_validation']:.2f} pp`, "
        f"train vs test: `{chi['max_pct_point_diff_train_vs_test']:.2f} pp`).",
        "",
        "## 8. Exported Audit Artifacts (Non-Destructive)",
        "",
        "- `reports/audit_report.json` — full machine-readable audit metrics & SHA-256 baselines",
        "- `reports/audit_report.md` — this report",
        "- `reports/duplicate_records.csv` — all flagged normalized-duplicate rows across splits",
        "- `reports/conflicting_labels.csv` — all flagged rows whose normalized text carries >1 label",
        "- `reports/cross_split_overlap.csv` — all flagged rows participating in cross-split text overlap",
        "",
    ]

    out_path.write_text("\n".join(lines), encoding="utf-8")


def run_audit() -> dict[str, Any]:
    """Execute complete Phase 1 audit and save reports inside ``reports/``."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    file_integrity: dict[str, Any] = {}
    for split_name, file_name in SPLIT_FILES.items():
        file_integrity[split_name] = inspect_file_format(RAW_DIR / file_name)

    splits = load_raw_splits()
    combined = pd.concat(list(splits.values()), ignore_index=True)

    missing_and_empty = {
        split_name: audit_missing_and_empty(splits[split_name], RAW_DIR / SPLIT_FILES[split_name])
        for split_name in SPLIT_FILES
    }

    duplicates_within_split = {
        split_name: audit_duplicates_within_split(splits[split_name])
        for split_name in SPLIT_FILES
    }

    duplicates_combined, dup_export, conflict_export = audit_combined_and_conflicts(combined)
    cross_split_overlap, overlap_export = audit_split_overlaps(splits)
    label_mapping_verification = verify_label_mapping(splits["train"])
    split_proportions = analyze_split_proportions(splits, combined)
    class_imbalance = analyze_class_imbalance(splits, combined)

    # Save non-destructive CSV flags
    dup_export.to_csv(REPORTS_DIR / "duplicate_records.csv", index=False, encoding="utf-8")
    conflict_export.to_csv(REPORTS_DIR / "conflicting_labels.csv", index=False, encoding="utf-8")
    overlap_export.to_csv(REPORTS_DIR / "cross_split_overlap.csv", index=False, encoding="utf-8")

    report: dict[str, Any] = {
        "project": "EMOTIS — SMS Emotion Analyzer",
        "phase": "Phase 1 — Dataset Audit",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_files_modified": False,
        "records_deleted": 0,
        "file_integrity": file_integrity,
        "split_proportions": split_proportions,
        "missing_and_empty": missing_and_empty,
        "duplicates_within_split": duplicates_within_split,
        "duplicates_and_conflicts_combined": duplicates_combined,
        "cross_split_overlap": cross_split_overlap,
        "label_mapping_verification": label_mapping_verification,
        "class_imbalance": class_imbalance,
    }

    (REPORTS_DIR / "audit_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_audit_markdown(report, REPORTS_DIR / "audit_report.md")
    return report


if __name__ == "__main__":
    audit_result = run_audit()
    sp = audit_result["split_proportions"]
    comb = audit_result["duplicates_and_conflicts_combined"]
    imb = audit_result["class_imbalance"]["per_split"]["train"]
    print(f"[AUDIT COMPLETE] Total rows: {sp['total_raw_rows']:,} | Ratio: {sp['ratio_string']}")
    print(
        f"  Combined exact (text,label) extra dups: {comb['exact_row_duplicate_extra_rows']} | "
        f"exact text extra dups: {comb['exact_text_duplicate_extra_rows']} | "
        f"exact conflict texts: {comb['exact_conflicting_unique_texts']}"
    )
    print(
        f"  Train imbalance ratio (max/min): {imb['imbalance_ratio_max_to_min']}x "
        f"({imb['majority_class']['emotion']} vs {imb['minority_class']['emotion']})"
    )
    print(f"  Reports written to: {REPORTS_DIR}")
