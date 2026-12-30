"""Choose more NUS SMS messages for V3 and write two identical blank sheets. Assigns and suggests no labels.

  python experiments/v3/annotation/build_more_sheets.py CORPUS.xml experiments/v3/data/batch1 --count 3000

CORPUS.xml is the file described in experiments/phase4/sms/SOURCE.md. The Phase 4 filters are used again. Left out as
well: everything by a sender of a locked message, so that V3 can later be tested on those; and all 600 Phase 4 messages,
every message of the earlier batches in experiments/v3/data, and whatever is nearly the same as one of these.
The new folder gets sheet_annotator_1.csv, sheet_annotator_2.csv and groups.csv, which has the corpus id of each message and
a number for its sender that is the same in every batch. dev_groups.csv has the same for the 200 development messages.
Annotators only get their own sheet.
Half the messages are a random draw and half contain an emotional cue word, as in Phase 4.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.phase4.sms import build_sheets as phase4  # noqa: E402
from experiments.v3 import dataset  # noqa: E402
from ml.evaluation.data_access import install_test_lock  # noqa: E402

KEY = dataset.LOCKED_KEY  # corpus ids and splits, no message texts
READ = {"dtype": str, "keep_default_na": False, "encoding": "utf-8-sig"}


def earlier_batches(data: Path) -> set[str]:
    """Corpus ids of all messages in earlier batches."""
    used: set[str] = set()
    for sheet in sorted(data.glob("*/sheet_annotator_1.csv")):
        groups = sheet.with_name("groups.csv")
        about = pd.read_csv(groups, **READ) if groups.exists() else pd.DataFrame()
        if "nus_id" not in about or set(about["id"]) != set(pd.read_csv(sheet, **READ)["id"]):
            raise SystemExit(f"{sheet.parent.name} has no complete groups.csv, so its messages could be chosen again.")
        used |= set(about["nus_id"])
    return used


def choose(corpus: Path, key: pd.DataFrame, review: pd.DataFrame, count: int, per_person: int, seed: int,
           name: str = "batch1", used: set[str] = frozenset()) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The new messages, and the senders of the development messages."""
    phase4.PER_PERSON = per_person
    pool = phase4.build_pool(corpus, review, np.random.default_rng(phase4.SEED))
    everything = phase4.load_corpus(corpus)
    names = phase4.name_like_words(everything["text"].tolist())
    # Messages from the older collection have the same ids as others. All of ours were sent by a contributor.
    everything = everything[everything["type"] == "send"].set_index("nus_id", verify_integrity=True)
    known = set(key["nus_id"]) | set(used)
    if missing := known - set(everything.index):
        raise SystemExit(f"{len(missing)} known messages are not in this file, so it is not the corpus used before.")
    numbers = {user: str(n) for n, user in enumerate(sorted(everything["user"].dropna().unique()), 1)}
    locked_senders = set(everything["user"].loc[key.loc[key["split"] != "dev", "nus_id"]].dropna())
    # Without a sender nobody can tell whether a locked message is by the same person.
    pool = pool[~pool["nus_id"].isin(known) & ~pool["user"].isin(locked_senders) & pool["user"].notna()]
    # The known messages are only compared here. They are redacted too, so that a different name does not hide a copy.
    texts = [phase4.redact(t, names) for t in everything["text"].loc[sorted(known)]]
    alike = {a for a, _ in dataset.similar(pool["text"].tolist(), texts)}
    pool = pool[[i not in alike for i in range(len(pool))]].sample(frac=1, random_state=seed)
    print(f"Left after removing known messages, near-duplicates of them and senders of locked ones: {len(pool):,}")
    drawn = pool.head(count // 2)
    rest = pool.drop(drawn.index)
    cue = rest[rest["text"].str.contains(phase4.CUES)].head(count - len(drawn))
    if len(drawn) + len(cue) < count:
        raise SystemExit(f"Only {len(drawn) + len(cue)} messages can be chosen for --count {count}. "
                         "Lower --count or raise --per-person.")
    pick = pd.concat([drawn, cue]).sample(frac=1, random_state=seed).reset_index(drop=True)
    pick["id"] = [f"{name}_{i:05d}" for i in range(1, len(pick) + 1)]
    pick["sender_group"] = pick["user"].map(numbers)
    dev = key.loc[key["split"] == "dev", ["id", "nus_id"]].copy()
    dev["sender_group"] = [numbers.get(user, "") for user in everything["user"].loc[dev["nus_id"]]]
    return pick, dev


def main() -> None:
    install_test_lock()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--count", type=int, default=3000)
    parser.add_argument("--per-person", type=int, default=phase4.PER_PERSON)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.folder.resolve().parent != dataset.DATA.resolve() or not re.fullmatch(r"[a-z0-9]+", args.folder.name):
        raise SystemExit(f"The new folder must be directly in {dataset.DATA}, where later batches look for it, and its name "
                         "may only have small letters and digits, such as batch1.")
    if args.folder.exists():
        raise SystemExit(f"{args.folder} already exists. This script never replaces sheets.")
    review_file = KEY.with_name("manual_review.csv")
    review = pd.read_csv(review_file, **READ) if review_file.exists() else pd.DataFrame(columns=["nus_id", "action", "find"])
    pick, dev = choose(args.corpus, pd.read_csv(KEY, **READ), review, args.count, args.per_person, args.seed,
                       args.folder.name, earlier_batches(dataset.DATA))
    args.folder.mkdir(parents=True)
    for number in (1, 2):
        pick[["id", "text"]].assign(label="", note="").to_csv(
            args.folder / f"sheet_annotator_{number}.csv", index=False, encoding="utf-8-sig")
    for file, rows in (("groups.csv", pick), ("dev_groups.csv", dev)):
        rows[["id", "nus_id", "sender_group"]].to_csv(args.folder / file, index=False, encoding="utf-8-sig")
    print(f"{len(pick)} messages by {pick['sender_group'].nunique()} senders written to {args.folder}")


if __name__ == "__main__":
    main()
