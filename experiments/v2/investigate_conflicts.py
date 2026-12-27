"""Read-only duplicate, label-conflict, and class-distribution audit."""

import csv
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path


DATASET_PATH = Path(__file__).parent / "raw" / "text.csv"
REPORT_PATH = Path(__file__).parent / "conflict_audit_report.txt"
MESSAGE_COLUMN = "text"
LABEL_COLUMN = "label"
LABEL_MAP = {
    "0": "sadness",
    "1": "joy",
    "2": "love",
    "3": "anger",
    "4": "fear",
    "5": "surprise",
}


@dataclass
class ExactMessage:
    count: int = 0
    labels: Counter[str] = field(default_factory=Counter)


@dataclass
class NormalizedMessage:
    count: int = 0
    labels: Counter[str] = field(default_factory=Counter)
    exact_variants: int = 0
    has_exact_label_conflict: bool = False
    examples: list[str] = field(default_factory=list)


def normalize_message(text: str) -> str:
    return " ".join(text.split()).casefold()


def inspect_dataset(
    dataset_path: Path = DATASET_PATH, report_path: Path = REPORT_PATH
) -> str:
    exact_messages: dict[str, ExactMessage] = {}
    label_counts: Counter[str] = Counter()
    total_rows = 0
    empty_message_rows = 0
    zero_based_index = True
    one_based_index = True

    with dataset_path.open("r", encoding="utf-8-sig", newline="") as dataset:
        reader = csv.DictReader(dataset)
        columns = reader.fieldnames
        if columns is None:
            raise ValueError(f"CSV has no header row: {dataset_path}")
        if MESSAGE_COLUMN not in columns or LABEL_COLUMN not in columns:
            raise ValueError(
                f"Expected columns {MESSAGE_COLUMN!r} and {LABEL_COLUMN!r}; "
                f"found: {columns}"
            )
        index_column = columns[0]

        for row in reader:
            row_number = total_rows
            total_rows += 1
            index_value = (row.get(index_column) or "").strip()
            zero_based_index &= index_value == str(row_number)
            one_based_index &= index_value == str(row_number + 1)

            message = row.get(MESSAGE_COLUMN) or ""
            raw_label = (row.get(LABEL_COLUMN) or "").strip()
            if raw_label:
                label_counts[raw_label] += 1
            if not message.strip():
                empty_message_rows += 1
                continue

            record = exact_messages.setdefault(message, ExactMessage())
            record.count += 1
            if raw_label:
                record.labels[raw_label] += 1

    exact_duplicate_groups = 0
    exact_duplicate_rows = 0
    exact_conflict_groups = 0
    normalized_messages: dict[str, NormalizedMessage] = {}

    for text, exact_record in exact_messages.items():
        if exact_record.count > 1:
            exact_duplicate_groups += 1
            exact_duplicate_rows += exact_record.count - 1
        if len(exact_record.labels) > 1:
            exact_conflict_groups += 1

        normalized = normalize_message(text)
        group = normalized_messages.setdefault(normalized, NormalizedMessage())
        group.count += exact_record.count
        group.labels.update(exact_record.labels)
        group.exact_variants += 1
        group.has_exact_label_conflict |= len(exact_record.labels) > 1
        if len(group.examples) < 3:
            group.examples.append(text)

    normalized_duplicate_groups = sum(
        group.count > 1 for group in normalized_messages.values()
    )
    normalized_duplicate_rows = sum(
        group.count - 1 for group in normalized_messages.values() if group.count > 1
    )
    duplicate_label_group_counts = Counter()
    for group in normalized_messages.values():
        if group.count <= 1:
            continue
        label_count = len(group.labels)
        if label_count == 1:
            duplicate_label_group_counts["one consistent label"] += 1
        elif label_count == 2:
            duplicate_label_group_counts["two different labels"] += 1
        elif label_count > 2:
            duplicate_label_group_counts["more than two different labels"] += 1
        else:
            duplicate_label_group_counts["no non-empty labels"] += 1

    conflicting_groups = [
        (text, group)
        for text, group in normalized_messages.items()
        if len(group.labels) > 1
    ]
    conflicting_rows = sum(group.count for _, group in conflicting_groups)
    normalization_variant_conflicts = sum(
        group.exact_variants > 1 for _, group in conflicting_groups
    )
    normalization_only_conflicts = sum(
        group.exact_variants > 1 and not group.has_exact_label_conflict
        for _, group in conflicting_groups
    )
    exact_label_conflict_in_normalized_groups = sum(
        group.has_exact_label_conflict for _, group in conflicting_groups
    )

    lines = [
        "EMOTIS V2 conflict and duplicate audit",
        "=" * 39,
        f"Dataset: {dataset_path}",
        f"Rows: {total_rows:,}",
        f"Columns: {', '.join(columns)}",
        f"Blank first-column header: {not bool(index_column.strip())}",
        "",
        "First-column index check",
        "-" * 25,
    ]
    if zero_based_index:
        lines.append(
            "Result: first column is a consecutive, unique zero-based row index "
            f"(0 through {total_rows - 1:,})."
        )
        lines.append(
            "Conclusion: it is consistent with a dataset-export index, not a "
            "message or label field."
        )
    elif one_based_index:
        lines.append(
            "Result: first column is a consecutive, unique one-based row index "
            f"(1 through {total_rows:,})."
        )
        lines.append(
            "Conclusion: it is consistent with a dataset-export index, not a "
            "message or label field."
        )
    else:
        lines.append(
            "Result: first column does not match a complete zero-based or "
            "one-based sequential row index."
        )
        lines.append("Conclusion: its role cannot be confirmed as a simple index.")
    lines.append(f"Blank/whitespace-only messages: {empty_message_rows:,}")

    lines.extend(
        [
            "",
            "Duplicate counts",
            "-" * 16,
            "Exact-text duplicates (message text must match character-for-character):",
            f"  Duplicate groups: {exact_duplicate_groups:,}",
            f"  Extra occurrences beyond one per group: {exact_duplicate_rows:,}",
            f"Exact-text groups with multiple non-empty labels: {exact_conflict_groups:,}",
            "Case/whitespace-normalized duplicates (casefold + collapse whitespace):",
            f"  Duplicate groups: {normalized_duplicate_groups:,}",
            f"  Extra occurrences beyond one per group: {normalized_duplicate_rows:,}",
            "",
            "Normalized duplicate groups by number of distinct non-empty labels",
            "-" * 69,
            f"  One consistent label: "
            f"{duplicate_label_group_counts['one consistent label']:,}",
            f"  Two different labels: "
            f"{duplicate_label_group_counts['two different labels']:,}",
            f"  More than two different labels: "
            f"{duplicate_label_group_counts['more than two different labels']:,}",
            f"  No non-empty labels: "
            f"{duplicate_label_group_counts['no non-empty labels']:,}",
            "",
            "Conflicting-label impact",
            "-" * 24,
            f"Conflicting normalized groups: {len(conflicting_groups):,}",
            f"Rows in conflicting groups: {conflicting_rows:,} / {total_rows:,}",
            (
                "Percentage of all rows in conflicting groups: "
                f"{conflicting_rows / total_rows * 100:.2f}%"
                if total_rows
                else "Percentage of all rows in conflicting groups: n/a"
            ),
            "Conflicting groups with multiple exact text variants: "
            f"{normalization_variant_conflicts:,}",
            "Conflicts created only after case/whitespace normalization "
            "(no exact text had multiple labels): "
            f"{normalization_only_conflicts:,}",
            "Conflicting groups that already contain an exact-text label "
            f"conflict: {exact_label_conflict_in_normalized_groups:,}",
            (
                "Rows remaining after excluding every row in conflicting "
                f"groups: {total_rows - conflicting_rows:,}"
            ),
            "This remaining-row estimate excludes conflict groups only; it does "
            "not exclude empty messages, missing labels, or other quality issues.",
            "",
            "Numeric label meanings and class distribution",
            "-" * 45,
            "Local verification: ml/preprocessing/preprocess.py defines LABEL_MAP "
            "with the mapping below; README.md identifies the source as "
            "dair-ai/emotion and cites CARER (Saravia et al., 2018). "
            "No upstream dataset documentation was found locally in experiments/v2.",
        ]
    )
    for number, emotion in LABEL_MAP.items():
        lines.append(
            f"  {number} = {emotion}: {label_counts[number]:,} "
            f"({label_counts[number] / total_rows * 100:.2f}% of all rows)"
            if total_rows
            else f"  {number} = {emotion}: {label_counts[number]:,}"
        )
    unknown_labels = {
        label: count for label, count in sorted(label_counts.items()) if label not in LABEL_MAP
    }
    if unknown_labels:
        lines.append("  Other label values:")
        lines.extend(f"    {label!r}: {count:,}" for label, count in unknown_labels.items())

    lines.extend(
        [
            "",
            "Twenty representative conflicting examples",
            "-" * 42,
            "Examples are ordered by occurrence count (descending). Text is shown "
            "using repr() and truncated to 180 characters.",
        ]
    )
    ranked_conflicts = sorted(
        conflicting_groups,
        key=lambda item: (-item[1].count, item[0]),
    )[:20]
    for number, (normalized_text, group) in enumerate(ranked_conflicts, start=1):
        label_summary = ", ".join(
            f"{label} ({LABEL_MAP.get(label, 'unknown label')}): {count}"
            for label, count in sorted(group.labels.items())
        )
        lines.append(
            f"{number:02d}. Occurrences: {group.count}; distinct labels: "
            f"{len(group.labels)}; exact text variants: {group.exact_variants}"
        )
        lines.append(f"    Labels: {label_summary}")
        lines.append(f"    Normalized text: {normalized_text[:180]!r}")
        for variant_number, variant in enumerate(group.examples, start=1):
            excerpt = variant if len(variant) <= 180 else variant[:177] + "..."
            lines.append(f"    Original variant {variant_number}: {excerpt!r}")

    lines.extend(
        [
            "",
            "Interpretation note",
            "-" * 18,
            "A normalized conflict with multiple exact text variants shows that "
            "case/whitespace normalization grouped different literal strings. "
            "This audit cannot determine whether those strings have different "
            "meanings; the examples require human review.",
            "No rows were changed, deleted, sampled, or used for model training.",
        ]
    )
    report = "\n".join(lines) + "\n"
    report_path.write_text(report, encoding="utf-8")
    return report


if __name__ == "__main__":
    print(inspect_dataset(), end="")
