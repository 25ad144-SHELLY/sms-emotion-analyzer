"""Read-only feasibility audit and sampling-plan report for EMOTIS V2."""

import csv
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
V2_PATH = Path(__file__).parent / "raw" / "text.csv"
V1_RAW = ROOT / "ml" / "data" / "raw"
REPORT_PATH = Path(__file__).parent / "sampling_plan_report.txt"
SPLITS = ("training", "validation", "test")
LABEL_NAMES = {
    "0": "sadness",
    "1": "joy",
    "2": "love",
    "3": "anger",
    "4": "fear",
    "5": "surprise",
}
TARGET_ROWS = 100_000
PARTS = (("train", 80_000), ("validation", 10_000), ("test", 10_000))


@dataclass
class MessageGroup:
    count: int = 0
    labels: Counter[str] = field(default_factory=Counter)
    exact_texts: set[str] = field(default_factory=set)


def normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def read_v1_split(path: Path) -> tuple[set[str], set[str], Counter[str], int]:
    exact: set[str] = set()
    normalized: set[str] = set()
    labels: Counter[str] = Counter()
    rows = 0
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or "text" not in reader.fieldnames:
            raise ValueError(f"Expected a text column in V1 split: {path}")
        for row in reader:
            rows += 1
            text = row.get("text") or ""
            label = (row.get("label") or "").strip()
            if text.strip():
                exact.add(text)
                normalized.add(normalize(text))
            if label:
                labels[label] += 1
    return exact, normalized, labels, rows


def largest_remainder(counts: Counter[str], total: int) -> dict[str, int]:
    population = sum(counts.values())
    if total > population:
        raise ValueError(f"Requested {total:,} rows from a pool of {population:,}")
    if population == 0:
        return {label: 0 for label in LABEL_NAMES}

    allocation = {
        label: total * counts[label] // population for label in LABEL_NAMES
    }
    remainders = {
        label: total * counts[label] % population for label in LABEL_NAMES
    }
    remaining = total - sum(allocation.values())
    for label in sorted(LABEL_NAMES, key=lambda item: (-remainders[item], int(item)))[
        :remaining
    ]:
        allocation[label] += 1
    return allocation


def build_report() -> str:
    groups: dict[str, MessageGroup] = {}
    v2_rows = 0
    raw_label_counts: Counter[str] = Counter()
    with V2_PATH.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or "text" not in reader.fieldnames or "label" not in reader.fieldnames:
            raise ValueError(f"Expected text and label columns in {V2_PATH}")
        for row in reader:
            v2_rows += 1
            text = row.get("text") or ""
            label = (row.get("label") or "").strip()
            raw_label_counts[label] += 1
            key = normalize(text)
            group = groups.setdefault(key, MessageGroup())
            group.count += 1
            group.exact_texts.add(text)
            if label:
                group.labels[label] += 1

    conflict_groups = {
        key for key, group in groups.items() if len(group.labels) > 1
    }
    clean_groups = {
        key: group
        for key, group in groups.items()
        if len(group.labels) == 1 and key
    }
    clean_class_counts = Counter(
        next(iter(group.labels)) for group in clean_groups.values()
    )

    v1_data = {
        split: read_v1_split(V1_RAW / f"{split}.csv") for split in SPLITS
    }
    v1_exact_union = set().union(*(v1_data[name][0] for name in SPLITS))
    v1_normalized_union = set().union(*(v1_data[name][1] for name in SPLITS))

    overlap_keys_by_split = {
        split: clean_groups.keys() & v1_data[split][1] for split in SPLITS
    }
    overlap_keys_any_v1 = clean_groups.keys() & v1_normalized_union
    eligible_after_v1_exclusion = {
        key: group for key, group in clean_groups.items() if key not in v1_normalized_union
    }
    eligible_counts = Counter(
        next(iter(group.labels)) for group in eligible_after_v1_exclusion.values()
    )
    proposed_counts = largest_remainder(eligible_counts, TARGET_ROWS)

    train_counts = largest_remainder(proposed_counts, PARTS[0][1])
    remaining_after_train = Counter(
        {
            label: proposed_counts[label] - train_counts[label]
            for label in LABEL_NAMES
        }
    )
    validation_counts = largest_remainder(
        remaining_after_train, PARTS[1][1]
    )
    test_counts = Counter(
        {
            label: remaining_after_train[label] - validation_counts[label]
            for label in LABEL_NAMES
        }
    )

    lines = [
        "EMOTIS V2 100K sampling feasibility and plan",
        "=" * 46,
        f"Source data: {V2_PATH.relative_to(ROOT)} ({v2_rows:,} rows)",
        "This report is an audit and proposal only. It does not create or modify "
        "a sampled dataset.",
        "",
        "1. Label-map verification",
        "-" * 26,
        "The Hugging Face dataset card for dair-ai/emotion states that the data "
        "contains six English Twitter emotion classes and gives these label IDs:",
        "https://huggingface.co/datasets/dair-ai/emotion",
        "  0 sadness; 1 joy; 2 love; 3 anger; 4 fear; 5 surprise.",
        "This agrees with the local V1 LABEL_MAP in ml/preprocessing/preprocess.py. "
        "The card says the unsplit configuration contains 416,809 examples and "
        "limits use to educational and research purposes; check applicable terms "
        "before redistribution.",
        "",
        "2. Candidate-pool rules and counts",
        "-" * 34,
        f"Original rows: {v2_rows:,}",
        f"Normalized message groups: {len(groups):,}",
        f"Conflicting groups excluded in full: {len(conflict_groups):,}",
        (
            f"Rows belonging to those conflicting groups: "
            f"{sum(groups[key].count for key in conflict_groups):,}"
        ),
        f"Unique, non-conflicting normalized messages before V1 overlap removal: "
        f"{len(clean_groups):,}",
        "This retains exactly one candidate per normalized message and its single "
        "observed label. Empty messages or unknown labels, if any, are not eligible.",
        "",
        "3. V1 overlap audit (raw split files)",
        "-" * 36,
    ]
    v1_total_rows = 0
    for split in SPLITS:
        _, _, labels, rows = v1_data[split]
        v1_total_rows += rows
        lines.append(
            f"V1 {split}: {rows:,} rows; {len(v1_data[split][0]):,} distinct "
            f"non-empty exact texts; {len(v1_data[split][1]):,} distinct "
            f"normalized texts."
        )
        lines.append(
            f"  V2 clean candidates matching this V1 split after normalization: "
            f"{len(overlap_keys_by_split[split]):,} unique messages."
        )
        lines.append(
            "  V1 label distribution: "
            + ", ".join(
                f"{LABEL_NAMES.get(label, 'unknown ' + label)} {labels[label]:,}"
                for label in LABEL_NAMES
            )
        )
    lines.extend(
        [
            f"Combined V1 raw rows: {v1_total_rows:,}.",
            f"V2 clean candidate messages with exact-text overlap in any V1 split: "
            f"{len(clean_groups.keys() & v1_exact_union):,}.",
            f"V2 clean candidate messages with normalized overlap in any V1 split: "
            f"{len(overlap_keys_any_v1):,}.",
            "Per-split overlap counts can include the same V2 candidate more than "
            "once if it appears in multiple V1 splits; the combined count is unique.",
        ]
    )
    pairwise_lines = []
    for left_index, left in enumerate(SPLITS):
        for right in SPLITS[left_index + 1 :]:
            shared = v1_data[left][1] & v1_data[right][1]
            pairwise_lines.append(
                f"  {left} vs {right}: {len(shared):,} normalized shared messages"
            )
    lines.extend(["V1 split-to-split normalized overlap:", *pairwise_lines])

    lines.extend(
        [
            "",
            "4. Class capacity after conflict and V1-overlap exclusion",
            "-" * 57,
            f"Unique candidates remaining after excluding all normalized V1 overlap: "
            f"{len(eligible_after_v1_exclusion):,}.",
            "Candidate counts by verified emotion:",
        ]
    )
    for label, emotion in LABEL_NAMES.items():
        lines.append(
            f"  {emotion}: {eligible_counts[label]:,} available; "
            f"{proposed_counts[label]:,} proposed for 100K."
        )
    lines.append(
        "Feasibility: "
        + (
            "YES — each proposed class allocation is within the available "
            "non-overlapping candidate count."
            if all(proposed_counts[label] <= eligible_counts[label] for label in LABEL_NAMES)
            and sum(eligible_counts.values()) >= TARGET_ROWS
            else "NO — 100,000 disjoint rows are not available under these exclusions."
        )
    )

    lines.extend(
        [
            "",
            "5. Proposed 80K/10K/10K split allocation",
            "-" * 39,
            "Recommend proportional stratification on the non-overlapping candidate "
            "pool (preserves its natural class proportions), largest-remainder "
            "rounding to exactly 100,000, then stratified selection without "
            "replacement.",
            "Counts by class for a proportional 100K sample and each split:",
            f"  {'emotion':<12} {'100K':>9} {'train':>9} {'validation':>12} {'test':>9}",
        ]
    )
    for label, emotion in LABEL_NAMES.items():
        lines.append(
            f"  {emotion:<12} {proposed_counts[label]:>9,} "
            f"{train_counts[label]:>9,} {validation_counts[label]:>12,} "
            f"{test_counts[label]:>9,}"
        )
    lines.append(
        "The 10K validation and test rows are separate and are not used to fit the "
        "model. Split rows must be selected from distinct canonical message keys."
    )

    lines.extend(
        [
            "",
            "6. Recommended creation procedure (pending approval)",
            "-" * 49,
            "1. Read the source without changing it; validate text/label fields and "
            "the expected six label IDs.",
            "2. Canonicalize messages only for grouping (casefold and collapse "
            "whitespace); preserve original message text in the eventual output.",
            "3. Exclude every canonical group containing more than one distinct "
            "label, including all its source rows.",
            "4. Exclude groups with missing/unknown labels or empty canonical text.",
            "5. Keep one record per remaining canonical key.",
            "6. Exclude all candidates matching any V1 raw training, validation, "
            "or test text under the same canonicalization. This conservative "
            "choice protects comparisons against every V1 split.",
            "7. Randomly select 100,000 candidates without replacement, stratified "
            "proportionally by label, using a recorded fixed seed (for example, "
            "42); use largest-"
            "remainder rounding for exact row totals.",
            "8. Assign the selected unique keys to train/validation/test in an "
            "80,000/10,000/10,000 stratified allocation; verify no key overlap "
            "across splits and report actual class counts.",
            "9. Keep the eventual V2 outputs and audit artifacts under "
            "experiments/v2/; do not alter V1 files.",
            "",
            "7. Limitations and interpretation",
            "-" * 35,
            "The supplied 416,809-row source is the unsplit dair-ai/emotion corpus, "
            "not a separate SMS collection. The dataset card describes English "
            "Twitter messages, so results may not transfer to SMS language or "
            "deployment data.",
            "A label conflict exists even for identical text in this corpus. "
            "Dropping all conflicting groups removes ambiguous supervision but "
            "also removes potentially useful or minority-class examples.",
            "Excluding normalized overlap with every V1 split improves the "
            "independence of comparisons, but removes known examples and may "
            "slightly change class proportions. Recheck feasibility after every "
            "approved filtering rule.",
            "Proportional stratification preserves source prevalence; it does not "
            "balance Love or Surprise. Oversampling duplicate texts is not "
            "recommended for the dataset files because it creates leakage. "
            "Training-time class weighting can be considered later, separately.",
            "This file records the proposal. The approved sample creation and its "
            "validation are documented separately in "
            "experiments/v2/sampling_execution_report.txt.",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    report = build_report()
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(report, end="")
