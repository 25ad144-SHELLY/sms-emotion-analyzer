"""Check both completed sheets, report agreement and write the agreed labels.

Usage: python experiments/phase4/sms/merge_labels.py
Disagreements go to ``adjudication.csv``. Discuss them, fill in ``final_label``, and run this again.
Writes ``sms_dev.csv`` and ``sms_locked.csv`` once nothing is missing. No model is involved.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sklearn.metrics import cohen_kappa_score

HERE = Path(__file__).parent
LABELS = {"sadness", "joy", "love", "anger", "fear", "surprise", "neutral", "unclear"}


def read(name: str) -> pd.DataFrame:
    return pd.read_csv(HERE / name, dtype=str, keep_default_na=False, encoding="utf-8-sig").set_index("id")


def check(df: pd.DataFrame, column: str, name: str) -> None:
    df[column] = df[column].str.strip().str.lower()
    bad = df.index[~df[column].isin(LABELS)]
    if len(bad):
        raise SystemExit(f"{name}: {len(bad)} rows have a missing or invalid {column}, e.g. {list(bad[:5])}")


def main() -> None:
    a, b, key = read("sheet_annotator_1.csv"), read("sheet_annotator_2.csv"), read("sheet_key.csv")
    check(a, "label", "annotator 1")
    check(b, "label", "annotator 2")
    if set(a.index) != set(b.index) or set(a.index) != set(key.index):
        raise SystemExit("The sheets do not contain the same ids.")
    b = b.loc[a.index]
    print(f"Raw agreement {(a['label'] == b['label']).mean():.1%}, "
          f"Cohen's kappa {cohen_kappa_score(a['label'], b['label']):.3f} on {len(a)} messages")
    personal = a["note"].str.contains("personal", case=False) | b["note"].str.contains("personal", case=False)
    final = a["label"].where(a["label"] == b["label"])
    path = HERE / "adjudication.csv"
    open_ids = final.index[final.isna() & ~personal]
    if len(open_ids):
        if not path.exists():
            pd.DataFrame({"text": a["text"], "label_1": a["label"], "label_2": b["label"], "final_label": ""}).loc[
                open_ids].to_csv(path, encoding="utf-8-sig")
            raise SystemExit(f"{len(open_ids)} disagreements written to {path.name}. Fill in final_label and run again.")
        adj = read(path.name)
        check(adj, "final_label", "adjudication")
        final.loc[open_ids] = adj["final_label"].reindex(open_ids)
        if final.loc[open_ids].isna().any():
            raise SystemExit("adjudication.csv does not cover every disagreement.")
    done = pd.DataFrame({"text": a["text"], "label": final, "stratum": key["stratum"].reindex(a.index)})[~personal]
    for split in ("dev", "locked"):
        part = done[key["split"].reindex(done.index) == split]
        part.to_csv(HERE / f"sms_{split}.csv", encoding="utf-8-sig")
        print(f"sms_{split}.csv: {len(part)} messages ({int(personal.sum())} removed as personal overall)")


if __name__ == "__main__":
    main()
