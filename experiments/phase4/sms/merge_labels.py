"""Check both completed sheets, report agreement and write the agreed labels.

Usage: python experiments/phase4/sms/merge_labels.py
Message texts must match ``sheet_original.csv``, the untouched copy written by build_sheets.py.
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
    if not (HERE / name).exists():
        raise SystemExit(f"{name} is missing.")
    try:
        text = (HERE / name).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise SystemExit(f'{name}: not saved as UTF-8. In Excel, save it again as "CSV UTF-8".') from None
    # Excel separates columns with semicolons in some regions.
    header = text.split("\n", 1)[0]
    df = pd.read_csv(HERE / name, dtype=str, keep_default_na=False, encoding="utf-8-sig",
                     sep=";" if header.count(";") > header.count(",") else ",").set_index("id")
    if not df.index.is_unique:
        raise SystemExit(f"{name}: repeated ids, e.g. {list(df.index[df.index.duplicated()][:5])}")
    return df


def words(text: pd.Series) -> pd.Series:
    return text.str.split().str.join(" ")


def check(df: pd.DataFrame, column: str, name: str) -> None:
    df[column] = df[column].str.strip().str.lower()
    bad = df.index[~df[column].isin(LABELS)]
    if len(bad):
        raise SystemExit(f"{name}: {len(bad)} rows have a missing or invalid {column}, e.g. {list(bad[:5])}")


def main() -> None:
    a, b, key = read("sheet_annotator_1.csv"), read("sheet_annotator_2.csv"), read("sheet_key.csv")
    original = read("sheet_original.csv")
    if any(set(df.index) != set(original.index) for df in (a, b, key)):
        raise SystemExit("The sheets do not contain the same ids.")
    a, b = a.loc[original.index], b.loc[original.index]
    for df, name in ((a, "annotator 1"), (b, "annotator 2")):
        changed = df.index[words(df["text"]) != words(original["text"])]
        if len(changed):
            raise SystemExit(f"{name}: {len(changed)} messages differ from the original, e.g. {list(changed[:5])}. "
                             "Copy their text back from sheet_original.csv.")
        df["text"] = original["text"]
    # Personal messages are removed, so they need no label and do not count towards agreement.
    personal = a["note"].str.contains("personal", case=False) | b["note"].str.contains("personal", case=False)
    n_personal, a, b = int(personal.sum()), a[~personal].copy(), b[~personal].copy()
    check(a, "label", "annotator 1")
    check(b, "label", "annotator 2")
    print(f"Raw agreement {(a['label'] == b['label']).mean():.1%}, "
          f"Cohen's kappa {cohen_kappa_score(a['label'], b['label']):.3f} on {len(a)} messages")
    final = a["label"].where(a["label"] == b["label"])
    path = HERE / "adjudication.csv"
    open_ids = final.index[final.isna()]
    if len(open_ids):
        if not path.exists():
            pd.DataFrame({"text": a["text"], "label_1": a["label"], "label_2": b["label"], "final_label": ""}).loc[
                open_ids].to_csv(path, encoding="utf-8-sig")
            raise SystemExit(f"{len(open_ids)} disagreements written to {path.name}. Fill in final_label and run again.")
        adj = read(path.name)
        check(adj, "final_label", "adjudication")
        old = adj.reindex(open_ids)
        if (old["label_1"] != a["label"][open_ids]).any() or (old["label_2"] != b["label"][open_ids]).any():
            raise SystemExit("adjudication.csv does not match the sheets, which changed after it was written. "
                             "Move it away and run again.")
        final.loc[open_ids] = adj["final_label"].reindex(open_ids)
    done = pd.DataFrame({"text": a["text"], "label": final, "stratum": key["stratum"].reindex(a.index)})
    for split in ("dev", "locked"):
        part = done[key["split"].reindex(done.index) == split]
        part.to_csv(HERE / f"sms_{split}.csv", encoding="utf-8-sig")
        print(f"sms_{split}.csv: {len(part)} messages ({n_personal} removed as personal overall)")


if __name__ == "__main__":
    main()
