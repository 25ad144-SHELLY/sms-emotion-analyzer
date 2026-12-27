"""Create the approved deterministic V2 sample without changing source/V1 data."""

import csv
import hashlib
import random
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from plan_sampling import (
    LABEL_NAMES,
    PARTS,
    ROOT,
    SPLITS,
    V1_RAW,
    V2_PATH,
    largest_remainder,
    normalize,
    read_v1_split,
)


OUTPUT_DIR = Path(__file__).parent / "sampled"
EXECUTION_REPORT = Path(__file__).parent / "sampling_execution_report.txt"
SEED = 42
EXPECTED_ROWS = sum(rows for _, rows in PARTS)


@dataclass
class MessageGroup:
    text: str
    labels: set[str] = field(default_factory=set)
    rows: int = 0


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_sample() -> str:
    output_paths = {
        split: OUTPUT_DIR / f"{split}.csv" for split, _ in PARTS
    }
    if any(path.exists() for path in (*output_paths.values(), EXECUTION_REPORT)):
        raise FileExistsError(
            "V2 sample output already exists; refusing to overwrite any files."
        )

    source_hash_before = sha256_file(V2_PATH)
    groups: dict[str, MessageGroup] = {}
    source_rows = 0
    source_label_counts: Counter[str] = Counter()
    with V2_PATH.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or "text" not in reader.fieldnames or "label" not in reader.fieldnames:
            raise ValueError(f"Expected text and label columns in {V2_PATH}")
        for row in reader:
            source_rows += 1
            text = row.get("text") or ""
            label = (row.get("label") or "").strip()
            if label not in LABEL_NAMES:
                raise ValueError(
                    f"Unexpected or missing label {label!r} at source row "
                    f"{source_rows:,}"
                )
            source_label_counts[label] += 1
            key = normalize(text)
            group = groups.setdefault(key, MessageGroup(text=text))
            group.labels.add(label)
            group.rows += 1

    conflict_keys = {
        key for key, group in groups.items() if len(group.labels) > 1
    }
    v1_keys: set[str] = set()
    for split in SPLITS:
        _, normalized, _, _ = read_v1_split(V1_RAW / f"{split}.csv")
        v1_keys.update(normalized)

    eligible_by_label: dict[str, list[tuple[str, str, str]]] = {
        label: [] for label in LABEL_NAMES
    }
    for key, group in groups.items():
        if key in conflict_keys or not key or key in v1_keys or len(group.labels) != 1:
            continue
        label = next(iter(group.labels))
        eligible_by_label[label].append((key, group.text, label))

    eligible_counts = Counter(
        {label: len(rows) for label, rows in eligible_by_label.items()}
    )
    targets = largest_remainder(eligible_counts, EXPECTED_ROWS)
    train_targets = largest_remainder(targets, PARTS[0][1])
    remaining_targets = Counter(
        {label: targets[label] - train_targets[label] for label in LABEL_NAMES}
    )
    validation_targets = largest_remainder(
        remaining_targets, PARTS[1][1]
    )
    test_targets = Counter(
        {
            label: remaining_targets[label] - validation_targets[label]
            for label in LABEL_NAMES
        }
    )
    split_targets = {
        "train": train_targets,
        "validation": validation_targets,
        "test": test_targets,
    }

    rng = random.Random(SEED)
    selected_by_split: dict[str, list[tuple[str, str, str]]] = {
        split: [] for split, _ in PARTS
    }
    for label in LABEL_NAMES:
        candidates = eligible_by_label[label]
        if targets[label] > len(candidates):
            raise ValueError(
                f"Insufficient candidates for label {label}: "
                f"need {targets[label]:,}, have {len(candidates):,}"
            )
        selected = rng.sample(candidates, targets[label])
        rng.shuffle(selected)
        train_end = split_targets["train"][label]
        validation_end = train_end + split_targets["validation"][label]
        selected_by_split["train"].extend(selected[:train_end])
        selected_by_split["validation"].extend(selected[train_end:validation_end])
        selected_by_split["test"].extend(selected[validation_end:])

    OUTPUT_DIR.mkdir(exist_ok=True)
    for split, path in output_paths.items():
        with path.open("x", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(("text", "label"))
            writer.writerows(
                (text, label)
                for _, text, label in selected_by_split[split]
            )

    split_keys = {
        split: {key for key, _, _ in records}
        for split, records in selected_by_split.items()
    }
    split_names = list(split_keys)
    for left_index, left in enumerate(split_names):
        for right in split_names[left_index + 1 :]:
            if split_keys[left] & split_keys[right]:
                raise RuntimeError(f"Normalized-message leakage: {left} vs {right}")
    if any(keys & v1_keys for keys in split_keys.values()):
        raise RuntimeError("Sample unexpectedly overlaps a V1 split.")

    actual_counts = {
        split: Counter(label for _, _, label in records)
        for split, records in selected_by_split.items()
    }
    for split, target in split_targets.items():
        if len(selected_by_split[split]) != dict(PARTS)[split]:
            raise RuntimeError(f"{split} row count does not match the approved plan.")
        if actual_counts[split] != target:
            raise RuntimeError(f"{split} class distribution differs from the plan.")

    source_hash_after = sha256_file(V2_PATH)
    if source_hash_before != source_hash_after:
        raise RuntimeError("Source CSV changed during sample creation.")

    lines = [
        "EMOTIS V2 approved sample execution report",
        "=" * 43,
        f"Source: {V2_PATH.relative_to(ROOT)}",
        f"Source SHA-256 before: {source_hash_before}",
        f"Source SHA-256 after:  {source_hash_after}",
        f"Random seed: {SEED}",
        f"Source rows read: {source_rows:,}",
        f"Conflicting normalized groups excluded: {len(conflict_keys):,}",
        f"V1 normalized message keys excluded: {len(v1_keys):,}",
        f"Eligible unique candidates: {sum(eligible_counts.values()):,}",
        f"Selected rows: {EXPECTED_ROWS:,}",
        "",
        "Class distribution by output split:",
        f"{'emotion':<12} {'train':>9} {'validation':>12} {'test':>9} {'total':>9}",
    ]
    for label, emotion in LABEL_NAMES.items():
        lines.append(
            f"{emotion:<12} {actual_counts['train'][label]:>9,} "
            f"{actual_counts['validation'][label]:>12,} "
            f"{actual_counts['test'][label]:>9,} "
            f"{targets[label]:>9,}"
        )
    lines.extend(
        [
            "",
            "Verification:",
            f"  Train rows: {len(selected_by_split['train']):,}",
            f"  Validation rows: {len(selected_by_split['validation']):,}",
            f"  Test rows: {len(selected_by_split['test']):,}",
            "  No normalized message occurs in more than one V2 split: PASS",
            "  No normalized message overlaps any V1 raw split: PASS",
            "  Source SHA-256 unchanged during creation: PASS",
            "  V1 data and application files were not written by this script.",
            "",
            "Output files:",
            *(f"  {path.relative_to(ROOT)}" for path in output_paths.values()),
            "",
            "No model was trained.",
        ]
    )
    report = "\n".join(lines) + "\n"
    with EXECUTION_REPORT.open("x", encoding="utf-8", newline="") as output:
        output.write(report)
    return report


if __name__ == "__main__":
    print(create_sample(), end="")
