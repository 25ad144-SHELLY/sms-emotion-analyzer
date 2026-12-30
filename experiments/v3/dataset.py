"""Builds the V3 dataset from batches with two independent annotation sheets each, and checks it against PROTOCOL.md.

Nothing here creates or guesses a label. Problems name message ids, never message texts.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from experiments.v3.annotation.validate_annotations import ADJUDICATION_COLUMNS, VALID_ANNOTATIONS  # noqa: E402
from experiments.v3.labels import EMOTION_ORDER, MODEL_LABELS  # noqa: E402

DATA = Path(__file__).parent / "data"
COLUMNS = ["message_id", "message", "source", "annotator_1", "annotator_2", "final_label", "split"]
GROUP = "sender_group"  # extra column: a number for the sender, the same in every batch
CORPUS_ID = "nus_id"  # extra column: the message's id in the corpus, to compare it with the locked messages
LOCKED_KEY = ROOT / "experiments" / "phase4" / "sms" / "sheet_key.csv"  # ids and splits, no message texts
SPLITS = {"train": 0.7, "validation": 0.15, "test": 0.15}
# The fewest messages per emotion. PROTOCOL.md sets no number; below these, a per-emotion score is mostly noise.
FLOORS = {"train": 50, "validation": 20, "test": 20}
NEAR = 0.9  # cosine similarity of character sequences from which two messages count as near-duplicates
SOURCE_FIELDS = ("citation", "acquired", "method", "permission", "license", "sender_groups")
USES = {"annotation", "storage", "training", "evaluation"}
Row = dict[str, str]


class DatasetError(ValueError):
    """The dataset does not satisfy the protocol."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(f"- {p}" for p in problems))
        self.problems = problems


def read(path: Path, columns: Iterable[str]) -> list[Row]:
    if not path.is_file():
        raise DatasetError([f"{path.name} does not exist"])
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if missing := set(columns) - set(reader.fieldnames or []):
            raise DatasetError([f"{path.name} has no column {', '.join(sorted(missing))}"])
        return [{k: (v or "").strip() for k, v in row.items() if k} for row in reader]


def write(path: Path, columns: list[str], rows: list[Row]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as f:  # never replaces a file
        writer = csv.DictWriter(f, columns)
        writer.writeheader()
        writer.writerows(rows)


def normalise(text: str) -> str:
    """Messages that differ only in case, spacing or punctuation are the same. One without any word stays as it is."""
    return re.sub(r"\W+", " ", text.casefold()).strip() or text.strip()


def linked(rows: list[Row]) -> list[int]:
    """A group number per row. Rows by the same sender, or with almost the same text, share one."""
    parent = list(range(len(rows)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    senders: dict[tuple[str, str], int] = {}
    for i, row in enumerate(rows):
        if row.get(GROUP):
            parent[find(i)] = find(senders.setdefault((row["source"], row[GROUP]), i))
    for a, b in near_duplicates([r["message"] for r in rows]):
        parent[find(a)] = find(b)
    return [find(i) for i in range(len(rows))]


def similar(texts: list[str], others: list[str]) -> list[tuple[int, int]]:
    """Positions of every text and other text that are the same or nearly the same."""
    if not texts or not others:
        return []
    # Hashing learns nothing from the messages, so this cannot leak anything into the model.
    hashing = HashingVectorizer(analyzer="char_wb", ngram_range=(3, 3), alternate_sign=False)
    x, y = (hashing.transform([normalise(t) for t in part]) for part in (texts, others))
    pairs = []
    for start in range(0, len(texts), 1000):
        found = (x[start:start + 1000] @ y.T).tocoo()
        close = found.data >= NEAR
        pairs += [(start + int(a), int(b)) for a, b in zip(found.row[close], found.col[close], strict=True)]
    return pairs


def near_duplicates(texts: list[str]) -> list[tuple[int, int]]:
    return [(a, b) for a, b in similar(texts, texts) if a < b]


def locked_ids(key: Path = LOCKED_KEY) -> set[str]:
    """The ids of the locked messages, both ours and those of the corpus."""
    return {i for r in read(key, ("id", CORPUS_ID, "split")) if r["split"] != "dev" for i in (r["id"], r[CORPUS_ID]) if i}


def settle(row: Row, record: Row | None) -> tuple[str, str | None]:
    """The final label two independent labels lead to, or "" if there is none yet, and what is wrong."""
    a, b = row["annotator_1"], row["annotator_2"]
    if not {a, b} <= VALID_ANNOTATIONS:
        return "", "needs a valid label from both annotators"
    if a == b and a in MODEL_LABELS:
        return a, None
    if record is None:
        return "", None
    if (record["annotator_1"], record["annotator_2"]) != (a, b):
        return "", "was adjudicated with other labels than the annotators gave"
    if record["final_label"] not in VALID_ANNOTATIONS or not record["rationale"]:
        return "", "needs a valid final label and a rationale in the adjudication log"
    return record["final_label"] if record["final_label"] in MODEL_LABELS else "", None


def assign_splits(rows: list[Row], seed: int) -> None:
    """Give every group of linked rows one split, keeping the share of each emotion as even as the groups allow."""
    groups: dict[int, list[Row]] = defaultdict(list)
    for row, number in zip(rows, linked(rows), strict=True):
        groups[number].append(row)
    total = Counter(r["final_label"] for r in rows)
    left = {s: {e: total[e] * share for e in total} for s, share in SPLITS.items()}
    order = np.random.default_rng(seed).permutation(len(groups))
    shuffled = [list(groups.values())[i] for i in order]
    # Large groups first, while there is still room for them. Then those with the rarest emotions.
    for group in sorted(shuffled, key=lambda g: (-len(g), min(total[r["final_label"]] for r in g))):
        counts = Counter(r["final_label"] for r in group)
        # How much of what a split still needs this group would fill, relative to the size of the split and the emotion.
        best = max(SPLITS, key=lambda s: sum(n * left[s][e] / (total[e] * SPLITS[s]) / total[e] for e, n in counts.items()))
        for e, n in counts.items():
            left[best][e] -= n
        for row in group:
            row["split"] = best


def _read_batch(folder: Path, source: str) -> tuple[list[Row], list[Row], list[str]]:
    """Rows, adjudication records and problems of one folder with two finished sheets."""
    first, second = (read(folder / f"sheet_annotator_{n}.csv", ("id", "text", "label", "note")) for n in (1, 2))
    by_id = {r["id"]: r for r in second}
    if len(by_id) != len(second) or len({r["id"] for r in first}) != len(first) or by_id.keys() != {r["id"] for r in first}:
        raise DatasetError([f"{folder.name}: the two sheets must have the same ids, each once"])
    log, about = folder / "adjudication.csv", folder / "groups.csv"
    adjudicated = read(log, ADJUDICATION_COLUMNS) if log.is_file() else []
    records = {r["id"]: r for r in adjudicated}
    senders = {r["id"]: r for r in read(about, ("id", GROUP))} if about.is_file() else {}
    rows, problems = [], []
    for a in first:
        b = by_id[a["id"]]
        if normalise(a["text"]) != normalise(b["text"]):
            problems.append(f"{a['id']} has different texts in the two sheets")
        if "personal" in f"{a['note']} {b['note']}".lower():
            continue  # an annotator still saw private details in it
        known = senders.get(a["id"], {})
        row = {"message_id": a["id"], "message": a["text"], "source": source, "annotator_1": a["label"].lower(),
               "annotator_2": b["label"].lower(), "split": "", GROUP: known.get(GROUP, ""), CORPUS_ID: known.get(CORPUS_ID, "")}
        row["final_label"], problem = settle(row, records.get(a["id"]))
        if problem:
            problems.append(f"{a['id']} {problem}")
        elif not row["final_label"] and a["id"] not in records:
            problems.append(f"{a['id']} needs adjudication")
        rows.append(row)
    return rows, adjudicated, problems


def build(folders: list[Path], source: str, seed: int = 42) -> tuple[list[Row], list[Row]]:
    """Join finished batches. Returns the dataset rows and the joint adjudication log.

    Rows without a settled emotion stay in, with no label and no split.
    """
    rows, log, problems = [], [], []
    for folder in folders:
        for total, part in zip((rows, log, problems), _read_batch(folder, source), strict=True):
            total += part
    problems += [f"{i} is in more than one batch" for i, n in Counter(r["message_id"] for r in rows).items() if n > 1]
    problems += [f"corpus message {i} is in the batches {n} times"
                 for i, n in Counter(r[CORPUS_ID] for r in rows if r[CORPUS_ID]).items() if n > 1]
    if problems:
        raise DatasetError(problems)
    # Of messages that are the same, keep the first. If people settled on different emotions for them, keep none.
    same: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        if row["final_label"]:
            same[normalise(row["message"])].append(row)
    unwanted = set()
    for copies in same.values():
        agree = len({r["final_label"] for r in copies}) == 1
        unwanted |= {r["message_id"] for r in (copies[1:] if agree else copies)}
    rows = [r for r in rows if r["message_id"] not in unwanted]
    assign_splits([r for r in rows if r["final_label"]], seed)
    return rows, log


def _check_provenance(path: Path, sources: set[str]) -> tuple[list[str], dict]:
    if not path.is_file():
        return [f"{path.name} does not exist"], {}
    record = json.loads(path.read_text(encoding="utf-8"))
    problems = []
    for person in ("annotator_1", "annotator_2"):
        about = record.get("annotators", {}).get(person, {})
        if about.get("independent") is not True or about.get("ai_assisted") is not False:
            problems.append(f"{path.name} must state that {person} worked independently and without AI assistance")
    for source in sorted(sources):
        about = record.get("sources", {}).get(source, {})
        if empty := [f for f in SOURCE_FIELDS if not about.get(f)]:
            problems.append(f"{path.name}: source {source!r} needs {', '.join(empty)}")
        if missing := USES - set(about.get("permitted_uses", [])):
            problems.append(f"{path.name}: source {source!r} is not documented as permitted for {', '.join(sorted(missing))}")
    return problems, record


def check(folder: Path = DATA, floors: dict[str, int] = FLOORS, key: Path = LOCKED_KEY) -> list[Row]:
    """Return the labelled rows, or raise DatasetError with everything that breaks the protocol."""
    rows = read(folder / "dataset.csv", COLUMNS)
    log = folder / "adjudication.csv"
    records = {r["id"]: r for r in read(log, ADJUDICATION_COLUMNS)} if log.is_file() else {}
    problems, provenance = _check_provenance(folder / "provenance.json", {r["source"] for r in rows})
    try:
        locked = locked_ids(key)
    except DatasetError as exc:  # without the key nobody can tell which messages are locked
        locked = set()
        problems += exc.problems
    seen = Counter(r["message_id"] for r in rows)
    problems += [f"{i or 'a row without an id'} appears {n} times" for i, n in seen.items() if n > 1 or not i]
    for row in rows:
        name = row["message_id"]
        if name in locked or row.get(CORPUS_ID) in locked:
            problems.append(f"{name} belongs to the locked test messages")
        if not row["message"] or not row["source"]:
            problems.append(f"{name} needs a message and a source")
        label, problem = settle(row, records.get(name))
        if problem:
            problems.append(f"{name} {problem}")
        elif label != row["final_label"]:
            problems.append(f"{name} has a final label that the annotators and the adjudication log do not support")
        if row["split"] not in (SPLITS if row["final_label"] else {""}):
            problems.append(f"{name} needs a split exactly if it has a final label")
        known = provenance.get("sources", {}).get(row["source"], {}).get("sender_groups") == "recorded"
        if known and row["final_label"] and not row.get(GROUP):
            problems.append(f"{name} needs a {GROUP}, because its source records senders")
    labelled = [r for r in rows if r["final_label"]]
    texts, groups = defaultdict(list), defaultdict(list)
    for row, number in zip(labelled, linked(labelled), strict=True):
        texts[normalise(row["message"])].append(row["message_id"])
        groups[number].append(row)
    problems += [f"{', '.join(ids)} are the same message" for ids in texts.values() if len(ids) > 1]
    problems += [f"{', '.join(r['message_id'] for r in g[:5])} share a sender or nearly the same text but are in different splits"
                 for g in groups.values() if len({r["split"] for r in g}) > 1]
    counts = Counter((r["split"], r["final_label"]) for r in labelled)
    problems += [f"{split} has {counts[split, e]} {e} messages and needs at least {floor}"
                 for split, floor in floors.items() for e in EMOTION_ORDER if counts[split, e] < floor]
    if problems:
        raise DatasetError(problems)
    return labelled


def split_counts(rows: list[Row]) -> dict[str, dict[str, int]]:
    counts = Counter((r["split"], r["final_label"]) for r in rows)
    return {s: {e: counts[s, e] for e in EMOTION_ORDER} for s in SPLITS}
