"""Build two blank labelling sheets (200 development + 400 locked messages). Assigns no labels.

Usage: python experiments/phase4/sms/build_sheets.py SMSSpamCollection [--extra donated.csv]

The main file is the UCI format (``ham<TAB>message``). ``--extra`` is a CSV with a ``text`` column of
messages shared with consent; all of them are used. Half of the remaining places are a plain random
sample and half are drawn from messages with an emotional cue, because rare emotions would otherwise
hardly appear. The ``stratum`` column records which, so results can be reported separately.
Annotators do not see the stratum or the split.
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
from ml.evaluation.data_access import install_test_lock, load_split  # noqa: E402

HERE = Path(__file__).parent
N_DEV, N_LOCKED, SEED = 200, 400, 42
# General cue words written by hand; the model is not consulted, so it cannot favour itself.
CUES = re.compile(
    r"\b(?:love|miss|hate|sorry|sad|cry|happy|glad|excited|scared|afraid|worr\w+|nervous|angry|mad|annoy\w+|upset|"
    r"wow|omg|shock\w*|surpris\w+|hurt|lonely|proud|wtf|darling|dear|sweet\w*|not|never)\b|!{2,}|[:;]-?[()D]|"
    "[\u2600-\u27bf\U0001F300-\U0001FAFF]", re.IGNORECASE)


def redact(text: str) -> str:
    text = re.sub(r"\S+@\S+", "<EMAIL>", text)
    text = re.sub(r"(?:https?://|www\.)\S+", "<LINK>", text)
    return re.sub(r"\+?\d[\d\s-]{5,}\d", "<NUMBER>", text)


def norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def main() -> None:
    install_test_lock()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path)
    ap.add_argument("--extra", type=Path)
    a = ap.parse_args()
    out = [HERE / n for n in ("sheet_annotator_1.csv", "sheet_annotator_2.csv", "sheet_key.csv")]
    if any(p.exists() for p in out):
        raise SystemExit("Sheets already exist. Move them away first; this script never overwrites labels.")

    rows = [line.split("\t", 1) for line in a.source.read_text(encoding="utf-8").splitlines() if "\t" in line]
    pool = pd.DataFrame({"text": [t for kind, t in rows if kind == "ham"], "origin": "uci"})
    if a.extra:
        extra = pd.read_csv(a.extra, dtype=str, keep_default_na=False)[["text"]].assign(origin="donated")
        pool = pd.concat([extra, pool], ignore_index=True)
    pool["text"] = pool["text"].map(redact).str.strip()
    pool["k"] = pool["text"].map(norm)
    seen = {norm(t) for s in ("train", "validation") for t in load_split(s)[0]}
    pool = pool[(pool["text"] != "") & ~pool["k"].isin(seen - {""})]
    pool = pool.drop_duplicates("k" if (pool["k"] != "").all() else ["k", "text"]).reset_index(drop=True)

    rng = np.random.default_rng(SEED)
    total = N_DEV + N_LOCKED
    donated = pool.index[pool["origin"] == "donated"].to_numpy()[:total]
    rest = pool.index[pool["origin"] == "uci"].to_numpy()
    n_random = (total - len(donated)) // 2
    n_cue = total - len(donated) - n_random
    random_part = rng.choice(rest, n_random, replace=False)
    cue_pool = np.array([i for i in np.setdiff1d(rest, random_part) if CUES.search(pool.at[i, "text"])])
    if len(cue_pool) < n_cue:
        raise SystemExit(f"Only {len(cue_pool)} cue messages available, need {n_cue}.")
    cue_part = rng.choice(cue_pool, n_cue, replace=False)
    pick = pd.concat([pool.loc[donated].assign(stratum="donated"), pool.loc[random_part].assign(stratum="random"),
                      pool.loc[cue_part].assign(stratum="cue")]).sample(frac=1, random_state=SEED).reset_index(drop=True)
    pick["id"] = [f"sms{i:04d}" for i in range(1, total + 1)]
    # Each stratum is split one third development, two thirds locked.
    order = pick.groupby("stratum").cumcount() % 3
    pick["split"] = np.where(order == 0, "dev", "locked")
    pick[["id", "split", "stratum", "origin"]].to_csv(out[2], index=False, encoding="utf-8-sig")
    for p in out[:2]:
        pick[["id", "text"]].assign(label="", note="").to_csv(p, index=False, encoding="utf-8-sig")
    print(pick.groupby(["split", "stratum"]).size().to_string())


if __name__ == "__main__":
    main()
