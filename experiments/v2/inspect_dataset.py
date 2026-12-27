"""Read-only inspection of the EMOTIS V2 CSV dataset."""

import csv
from collections import Counter
from pathlib import Path
from statistics import mean, median


DATASET_PATH = Path(__file__).parent / "raw" / "text.csv"
MESSAGE_COLUMN = "text"
LABEL_COLUMN = "label"
EMOTIONS = ("sadness", "joy", "love", "anger", "fear", "surprise")


def inspect_dataset(path: Path = DATASET_PATH) -> None:
    missing_values: Counter[str] = Counter()
    label_counts: Counter[str] = Counter()
    message_lengths: list[int] = []
    # normalized message -> [number of records, first non-empty label, conflict]
    messages: dict[str, list[object]] = {}
    total_rows = 0
    empty_messages = 0

    with path.open("r", encoding="utf-8-sig", newline="") as dataset:
        reader = csv.DictReader(dataset)
        columns = reader.fieldnames
        if columns is None:
            raise ValueError(f"CSV has no header row: {path}")
        if MESSAGE_COLUMN not in columns or LABEL_COLUMN not in columns:
            raise ValueError(
                f"Expected columns {MESSAGE_COLUMN!r} and {LABEL_COLUMN!r}; "
                f"found: {columns}"
            )

        for row in reader:
            total_rows += 1
            for column in columns:
                value = row.get(column)
                if value is None or not value.strip():
                    missing_values[column] += 1

            message = row.get(MESSAGE_COLUMN) or ""
            label = (row.get(LABEL_COLUMN) or "").strip().casefold()
            if label:
                label_counts[label] += 1

            normalized_message = " ".join(message.split()).casefold()
            if not normalized_message:
                empty_messages += 1
                continue

            message_lengths.append(len(message))
            record = messages.get(normalized_message)
            if record is None:
                messages[normalized_message] = [1, label or None, False]
                continue

            record[0] = int(record[0]) + 1
            if label:
                if record[1] is None:
                    record[1] = label
                elif record[1] != label:
                    record[2] = True

    duplicate_rows = sum(int(record[0]) - 1 for record in messages.values())
    duplicate_groups = sum(int(record[0]) > 1 for record in messages.values())
    conflicting_groups = sum(bool(record[2]) for record in messages.values())
    conflicting_rows = sum(
        int(record[0]) for record in messages.values() if bool(record[2])
    )

    print(f"Dataset: {path}")
    print(f"Total rows: {total_rows:,}")
    print(f"Total columns: {len(columns)}")
    print(f"Column names: {', '.join(columns)}")

    print("\nMissing values by column:")
    for column in columns:
        print(f"  {column}: {missing_values[column]:,}")

    print(f"\nEmpty messages: {empty_messages:,}")
    print(
        "Duplicate messages (case/whitespace-normalized): "
        f"{duplicate_rows:,} extra rows across {duplicate_groups:,} groups"
    )
    print(
        "Conflicting labels (same normalized message, different non-empty labels): "
        f"{conflicting_groups:,} groups covering {conflicting_rows:,} rows"
    )

    print("\nSix-class label distribution:")
    valid_label_total = sum(label_counts.values())
    for emotion in EMOTIONS:
        count = label_counts[emotion]
        percentage = count / valid_label_total * 100 if valid_label_total else 0
        print(f"  {emotion}: {count:,} ({percentage:.2f}% of non-empty labels)")

    other_labels = {
        label: count
        for label, count in sorted(label_counts.items())
        if label not in EMOTIONS
    }
    if other_labels:
        print("  Other labels:")
        for label, count in other_labels.items():
            print(f"    {label}: {count:,}")

    if message_lengths:
        print("\nMessage length in characters (non-empty messages):")
        print(f"  Minimum: {min(message_lengths):,}")
        print(f"  Maximum: {max(message_lengths):,}")
        print(f"  Mean: {mean(message_lengths):,.2f}")
        print(f"  Median: {median(message_lengths):,.2f}")
    else:
        print("\nMessage length statistics: no non-empty messages found.")


if __name__ == "__main__":
    inspect_dataset()
