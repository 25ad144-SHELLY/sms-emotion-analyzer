"""Build two identical blank labelling sheets from the NUS SMS Corpus. Assigns no labels.

Usage:
  python experiments/phase4/sms/build_sheets.py CORPUS.xml --draft       (print messages for a privacy read)
  python experiments/phase4/sms/build_sheets.py CORPUS.xml [--extra donated.csv]

Source: smsCorpus_en_2015.03.09_all.xml (Chen & Kan, 2013). Filters: sent by the contributor, contributor
listed as 21 or older, at most 30 messages each, no operator/bank/sexually explicit messages, names replaced.
``manual_review.csv`` (kept out of Git) holds decisions from reading the draft: nus_id, action, find.
``drop`` removes a message and the next one in the fixed random order takes its place; ``name`` replaces
``find`` with <NAME>.

Half the places are a plain random draw and half come from messages with an emotional cue, because rare
emotions would otherwise hardly appear. Annotators do not see the stratum or the split.
"""

from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ml.evaluation.data_access import install_test_lock, load_split  # noqa: E402

HERE = Path(__file__).parent
N_DEV, N_LOCKED, SEED, PER_PERSON = 200, 400, 42, 30
ADULT = {"21-25", "26-30", "31-35", "36-40", "41-45", "46-50", "51-60"}
# General cue words written by hand; the model is not consulted, so it cannot favour itself.
CUES = re.compile(
    r"\b(?:love|miss|hate|sorry|sad|cry|happy|glad|excited|scared|afraid|worr\w+|nervous|angry|mad|annoy\w+|upset|"
    r"wow|omg|shock\w*|surpris\w+|hurt|lonely|proud|wtf|darling|dear|sweet\w*|not|never)\b|!{2,}|[:;]-?[()D]|"
    "[\u2600-\u27bf\U0001F300-\U0001FAFF]", re.IGNORECASE)
# Swearing alone is kept, because it often signals anger.
EXPLICIT = re.compile(
    r"\b(?:sex\w*|porn\w*|nude\w*|naked|horny|boobs?|tits?|nipples?|breasts?|dick|cock|penis|pussy|vagina|cum|cumming|"
    r"orgasm\w*|blow\s?jobs?|condoms?|masturbat\w*|erection|fuck(?:ed|ing)?\s+(?:me|her|him|u|you)\b(?!\s+(?:up|off|over)))\b",
    re.IGNORECASE)
OPERATOR = re.compile(
    r"\b(?:bank|a/?c|acct|account no|ifsc?|otp|pin|password|recharged?|flexi\w*|local sms|customer care|cust\w* care|"
    r"balance|validity|txn|debited|credited|dial|subscri\w+|toll free|promo\w*)\b", re.IGNORECASE)
GIVEN = frozenset(
    "john david michael james robert daniel jason kevin eric alex andrew ryan steve joe adam brian amy mary sarah jessica "
    "emily anna lisa jenny michelle rachel alice kate susan karen linda nancy julia laura joyce jane helen peggy ravi "
    "rahul priya kumar amit anil sunil neha pooja divya arun vijay suresh ramesh deepak sanjay ahmed fatima darren kelvin "
    "vincent jeremy desmond alvin jasmine cheryl ron kelly".split())
WORD = re.compile(r"[A-Za-z]+")


def _mid_sentence(text: str, i: int) -> bool:
    before = text[:i].rstrip()
    return bool(before) and before[-1] not in '.!?:~\n*"(-'


def name_like_words(texts: list[str]) -> set[str]:
    """Words capitalised mid-sentence that are rarely written in lowercase anywhere in the corpus."""
    lower, capital = Counter(), Counter()
    for t in texts:
        for m in WORD.finditer(t):
            w = m.group()
            lower[w] += w.islower()
            if len(w) > 2 and w[0].isupper() and w[1:].islower() and _mid_sentence(t, m.start()):
                capital[w] += 1
    return {w for w, c in capital.items() if lower[w.lower()] <= 0.25 * c}


def redact(text: str, names: set[str]) -> str:
    text = re.sub(r"\S+@\S+\.\S+", "<EMAIL>", text)
    text = re.sub(r"(?:https?://|www\.)\S+", "<LINK>", text)
    text = re.sub(r"\+?\d[\d\s-]{5,}\d", "<NUMBER>", text)
    text = re.sub(r"<[A-Z#]+>|[A-Za-z]+",
                  lambda m: "<NAME>" if m.group() in names or m.group().lower() in GIVEN else m.group(), text)
    return re.sub(r"\s+", " ", text).strip()


def norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def load_corpus(path: Path) -> pd.DataFrame:
    rows = []
    for _, m in ET.iterparse(path):
        if m.tag == "message":
            rows.append({"nus_id": m.get("id"), "text": (m.findtext("text") or "").strip(), "user": m.findtext(".//userID"),
                         "age": m.findtext(".//age"), "type": m.find("messageProfile").get("type")})
            m.clear()
    return pd.DataFrame(rows)


def build_pool(path: Path, review: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    df = load_corpus(path)
    names = name_like_words(df["text"].tolist())
    steps = {"corpus": len(df)}
    df = df[(df["type"] == "send") & df["age"].isin(ADULT)]
    steps["sent, 21 or older"] = len(df)
    df = df[~df["text"].str.contains(EXPLICIT) & ~df["text"].str.contains(OPERATOR)]
    steps["not explicit, operator or bank"] = len(df)
    df["k"] = df["text"].map(norm)
    seen = {norm(t) for s in ("train", "validation") for t in load_split(s)[0]}
    df = df[(df["k"] != "") & ~df["k"].isin(seen)].drop_duplicates("k")
    steps["unique, not in training data"] = len(df)
    df = df.iloc[rng.permutation(len(df))]
    df = df[df.groupby("user").cumcount() < PER_PERSON]
    steps[f"at most {PER_PERSON} per person"] = len(df)
    df["text"] = df["text"].map(lambda t: redact(t, names))
    for r in review[review["action"] == "name"].itertuples():
        hit = df["nus_id"] == r.nus_id
        df.loc[hit, "text"] = df.loc[hit, "text"].str.replace(r.find, "<NAME>", regex=False)
    print("Filter steps:", "; ".join(f"{k} {v:,}" for k, v in steps.items()))
    # Shuffle before applying drops, so that a drop only pulls in the next message and reorders nothing.
    df = df.sample(frac=1, random_state=SEED)
    return df[~df["nus_id"].isin(review.loc[review["action"] == "drop", "nus_id"])].assign(origin="nus")


def main() -> None:
    install_test_lock()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("corpus", type=Path)
    ap.add_argument("--extra", type=Path, help="CSV with a text column of consented messages; all are used")
    ap.add_argument("--draft", action="store_true", help="print the selection for a privacy read; write nothing")
    a = ap.parse_args()
    out = [HERE / n for n in ("sheet_annotator_1.csv", "sheet_annotator_2.csv", "sheet_key.csv", "sheet_original.csv")]
    if not a.draft and any(p.exists() for p in out):
        raise SystemExit("Sheets already exist. Move them away first; this script never overwrites labels.")
    rp = HERE / "manual_review.csv"
    review = (pd.read_csv(rp, dtype=str, keep_default_na=False) if rp.exists()
              else pd.DataFrame(columns=["nus_id", "action", "find"]))

    total = N_DEV + N_LOCKED
    pool = build_pool(a.corpus, review, np.random.default_rng(SEED))
    parts = []
    if a.extra:
        extra = pd.read_csv(a.extra, dtype=str, keep_default_na=False)[["text"]].head(total)
        extra["text"] = extra["text"].map(lambda t: redact(t, set()))
        parts.append(extra.assign(nus_id="", origin="donated", stratum="donated"))
    left = total - sum(map(len, parts))
    random_part = pool.head(left // 2)
    rest = pool.drop(random_part.index)
    cue_part = rest[rest["text"].str.contains(CUES)].head(left - len(random_part))
    if len(random_part) + len(cue_part) < left:
        raise SystemExit("Not enough messages after filtering.")
    parts += [random_part.assign(stratum="random"), cue_part.assign(stratum="cue")]
    pick = pd.concat(parts).sample(frac=1, random_state=SEED).reset_index(drop=True)
    if a.draft:
        for r in pick.sort_values("nus_id").itertuples():
            print(f"{r.nus_id}\t{r.text}")
        return
    pick["id"] = [f"sms{i:04d}" for i in range(1, total + 1)]
    # Each stratum is split one third development, two thirds locked.
    pick["split"] = np.where(pick.groupby("stratum").cumcount() % 3 == 0, "dev", "locked")
    pick[["id", "nus_id", "split", "stratum", "origin"]].to_csv(out[2], index=False, encoding="utf-8-sig")
    for p in out[:2]:
        pick[["id", "text"]].assign(label="", note="").to_csv(p, index=False, encoding="utf-8-sig")
    # Untouched copy of the messages; merge_labels.py checks both completed sheets against it.
    pick[["id", "text"]].to_csv(out[3], index=False, encoding="utf-8-sig")
    print(pick.groupby(["split", "stratum"]).size().to_string())
    print("Contributors:", pool.loc[pool["nus_id"].isin(pick["nus_id"]), "user"].nunique())


if __name__ == "__main__":
    main()
