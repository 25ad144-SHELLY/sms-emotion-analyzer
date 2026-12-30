"""Validate EMOTIS V3 independent development annotations and adjudication records.

Never prints SMS message contents, never touches locked test files, never invents
missing labels, and never creates train/validation/test splits.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from experiments.v3.labels import EMOTION_ORDER, MODEL_LABELS, NON_CLASS_LABELS  # noqa: E402

SMS_DIR = PROJECT_ROOT / "experiments" / "phase4" / "sms"
DEFAULT_ANNOTATOR_1 = SMS_DIR / "sheet_annotator_1_dev.csv"
DEFAULT_ANNOTATOR_2 = SMS_DIR / "sheet_annotator_2_dev.csv"
DEFAULT_ADJUDICATION = SMS_DIR / "adjudication_dev.csv"

VALID_ANNOTATIONS = MODEL_LABELS | NON_CLASS_LABELS
ADJUDICATION_COLUMNS = ["id", "annotator_1", "annotator_2", "final_label", "rationale"]


@dataclass
class SheetReport:
    name: str
    total_rows: int = 0
    labeled_count: int = 0
    missing_label_ids: list[str] = field(default_factory=list)
    invalid_labels: list[tuple[str, str]] = field(default_factory=list)
    duplicate_ids: list[str] = field(default_factory=list)
    missing_text_ids: list[str] = field(default_factory=list)
    distribution: dict[str, int] = field(default_factory=dict)


def _read_csv(path: Path, required_columns: set[str]) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        columns = set(reader.fieldnames or [])
        missing = required_columns - columns
        if missing:
            raise ValueError(f"{path.name} is missing required columns: {sorted(missing)}")
        return list(reader)


def _check_sheet(name: str, rows: list[dict[str, str]]) -> tuple[SheetReport, dict[str, str]]:
    report = SheetReport(name=name, total_rows=len(rows))
    seen: Counter[str] = Counter()
    counts: Counter[str] = Counter()
    labels_by_id: dict[str, str] = {}

    for idx, row in enumerate(rows, start=1):
        row_id = (row.get("id") or "").strip()
        if not row_id:
            row_id = f"<row {idx}>"
            report.missing_label_ids.append(row_id)
        seen[row_id] += 1

        text = (row.get("text") or "").strip()
        if not text:
            report.missing_text_ids.append(row_id)

        label = (row.get("label") or "").strip().lower()
        if not label:
            report.missing_label_ids.append(row_id)
        elif label not in VALID_ANNOTATIONS:
            report.invalid_labels.append((row_id, label))
        else:
            report.labeled_count += 1
            counts[label] += 1

        if row_id not in labels_by_id:
            labels_by_id[row_id] = label

    report.duplicate_ids = sorted(row_id for row_id, count in seen.items() if count > 1)
    report.distribution = {
        label: counts[label] for label in (*EMOTION_ORDER, *sorted(NON_CLASS_LABELS))
    }
    return report, labels_by_id


def cohens_kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Return Cohen's kappa over pairs of valid labels, or None if undefined."""
    if not pairs:
        return None
    n = len(pairs)
    observed = sum(1 for a, b in pairs if a == b) / n
    left = Counter(a for a, _ in pairs)
    right = Counter(b for _, b in pairs)
    labels = set(left) | set(right)
    expected = sum((left[label] / n) * (right[label] / n) for label in labels)
    if expected >= 1.0:
        return None
    return (observed - expected) / (1.0 - expected)


def validate_annotations(
    annotator_1_path: Path = DEFAULT_ANNOTATOR_1,
    annotator_2_path: Path = DEFAULT_ANNOTATOR_2,
    adjudication_path: Path | None = DEFAULT_ADJUDICATION,
) -> dict[str, Any]:
    """Run all V3 independent annotation and adjudication checks without printing SMS text."""
    rows_1 = _read_csv(annotator_1_path, {"id", "text", "label", "note"})
    rows_2 = _read_csv(annotator_2_path, {"id", "text", "label", "note"})

    sheet_1, labels_1 = _check_sheet("annotator_1", rows_1)
    sheet_2, labels_2 = _check_sheet("annotator_2", rows_2)

    ids_1 = set(labels_1)
    ids_2 = set(labels_2)
    only_in_1 = sorted(ids_1 - ids_2)
    only_in_2 = sorted(ids_2 - ids_1)
    common_ids = sorted(ids_1 & ids_2)

    both_valid_pairs: list[tuple[str, str]] = []
    disagreement_ids: list[str] = []
    unclear_ids: list[str] = []
    agreed_class_counts: Counter[str] = Counter()

    for row_id in common_ids:
        l1 = labels_1[row_id]
        l2 = labels_2[row_id]
        if l1 not in VALID_ANNOTATIONS or l2 not in VALID_ANNOTATIONS:
            continue
        both_valid_pairs.append((l1, l2))
        if l1 in NON_CLASS_LABELS or l2 in NON_CLASS_LABELS:
            unclear_ids.append(row_id)
        elif l1 != l2:
            disagreement_ids.append(row_id)
        else:
            agreed_class_counts[l1] += 1

    required_adjudication_ids = sorted(set(disagreement_ids) | set(unclear_ids))
    agreed_count = sum(1 for a, b in both_valid_pairs if a == b)
    agreement_rate = (agreed_count / len(both_valid_pairs)) if both_valid_pairs else None
    kappa = cohens_kappa(both_valid_pairs)

    adjudication_summary: dict[str, Any] = {
        "file_exists": False,
        "required_count": len(required_adjudication_ids),
        "present_count": 0,
        "missing_ids": list(required_adjudication_ids),
        "missing_final_label_ids": [],
        "missing_rationale_ids": [],
        "invalid_final_labels": [],
        "mismatched_original_labels": [],
    }
    if adjudication_path is not None and adjudication_path.exists():
        adjudication_summary["file_exists"] = True
        adj_rows = _read_csv(adjudication_path, set(ADJUDICATION_COLUMNS))
        by_id: dict[str, dict[str, str]] = {}
        for row in adj_rows:
            row_id = (row.get("id") or "").strip()
            if row_id:
                by_id[row_id] = row
        missing_ids: list[str] = []
        missing_final: list[str] = []
        missing_rationale: list[str] = []
        invalid_final: list[tuple[str, str]] = []
        mismatched_orig: list[str] = []
        for row_id in required_adjudication_ids:
            rec = by_id.get(row_id)
            if rec is None:
                missing_ids.append(row_id)
                continue
            final_label = (rec.get("final_label") or "").strip().lower()
            rationale = (rec.get("rationale") or "").strip()
            orig_1 = (rec.get("annotator_1") or "").strip().lower()
            orig_2 = (rec.get("annotator_2") or "").strip().lower()
            if not final_label:
                missing_final.append(row_id)
            elif final_label not in VALID_ANNOTATIONS:
                invalid_final.append((row_id, final_label))
            if not rationale:
                missing_rationale.append(row_id)
            if orig_1 != labels_1.get(row_id, "") or orig_2 != labels_2.get(row_id, ""):
                mismatched_orig.append(row_id)
        adjudication_summary.update({
            "present_count": len(required_adjudication_ids) - len(missing_ids),
            "missing_ids": missing_ids,
            "missing_final_label_ids": missing_final,
            "missing_rationale_ids": missing_rationale,
            "invalid_final_labels": invalid_final,
            "mismatched_original_labels": mismatched_orig,
        })

    independent_complete = (
        not sheet_1.missing_label_ids
        and not sheet_2.missing_label_ids
        and not sheet_1.invalid_labels
        and not sheet_2.invalid_labels
        and not sheet_1.duplicate_ids
        and not sheet_2.duplicate_ids
        and not sheet_1.missing_text_ids
        and not sheet_2.missing_text_ids
        and not only_in_1
        and not only_in_2
    )
    adjudication_complete = (
        independent_complete
        and not adjudication_summary["missing_ids"]
        and not adjudication_summary["missing_final_label_ids"]
        and not adjudication_summary["missing_rationale_ids"]
        and not adjudication_summary["invalid_final_labels"]
        and not adjudication_summary["mismatched_original_labels"]
    )

    return {
        "model_classes": list(EMOTION_ORDER),
        "non_class_dispositions": sorted(NON_CLASS_LABELS),
        "annotator_1": {
            "total_rows": sheet_1.total_rows,
            "labeled_count": sheet_1.labeled_count,
            "missing_label_count": len(sheet_1.missing_label_ids),
            "invalid_label_count": len(sheet_1.invalid_labels),
            "duplicate_id_count": len(sheet_1.duplicate_ids),
            "missing_text_count": len(sheet_1.missing_text_ids),
            "distribution": sheet_1.distribution,
        },
        "annotator_2": {
            "total_rows": sheet_2.total_rows,
            "labeled_count": sheet_2.labeled_count,
            "missing_label_count": len(sheet_2.missing_label_ids),
            "invalid_label_count": len(sheet_2.invalid_labels),
            "duplicate_id_count": len(sheet_2.duplicate_ids),
            "missing_text_count": len(sheet_2.missing_text_ids),
            "distribution": sheet_2.distribution,
        },
        "id_alignment": {
            "common_count": len(common_ids),
            "only_in_annotator_1": only_in_1,
            "only_in_annotator_2": only_in_2,
        },
        "agreement": {
            "paired_valid_count": len(both_valid_pairs),
            "agreed_count": agreed_count,
            "agreement_rate": round(agreement_rate, 4) if agreement_rate is not None else None,
            "cohens_kappa": round(kappa, 4) if kappa is not None else None,
            "disagreement_count": len(disagreement_ids),
            "unclear_count": len(unclear_ids),
            "agreed_class_counts": {label: agreed_class_counts[label] for label in EMOTION_ORDER},
        },
        "adjudication": adjudication_summary,
        "ready_for_adjudication": independent_complete,
        "ready_for_splitting": adjudication_complete,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate EMOTIS V3 independent development annotations (never prints SMS text)."
    )
    parser.add_argument("--annotator-1", type=Path, default=DEFAULT_ANNOTATOR_1)
    parser.add_argument("--annotator-2", type=Path, default=DEFAULT_ANNOTATOR_2)
    parser.add_argument("--adjudication", type=Path, default=DEFAULT_ADJUDICATION)
    args = parser.parse_args()
    report = validate_annotations(args.annotator_1, args.annotator_2, args.adjudication)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
