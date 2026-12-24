"""Leakage-safe preprocessing pipeline for the EMOTIS SMS Emotion Analyzer.

Reads raw splits from ``ml/data/raw/`` (never mutates them), applies
documented deduplication, ambiguity/conflict exclusion, and cross-split
leakage removal (preserving the original ``test.csv`` rows and labels),
performs stateless meaning-preserving text cleaning (HTML entities/artifacts,
URL normalization, safe unambiguous contraction expansion while preserving
emojis, punctuation, stopwords, and negation words), and writes cleaned
datasets into ``ml/data/processed/`` plus audit reports and charts into
``reports/``.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd
import seaborn as sns

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = REPO_ROOT / "ml" / "data" / "raw"
PROCESSED_DIR = REPO_ROOT / "ml" / "data" / "processed"
REPORTS_DIR = REPO_ROOT / "reports"

RAW_SPLIT_FILES: dict[str, str] = {
    "train": "training.csv",
    "validation": "validation.csv",
    "test": "test.csv",
}

OUTPUT_SPLIT_FILES: dict[str, str] = {
    "train": "train_clean.csv",
    "validation": "validation_clean.csv",
    "test": "test_clean.csv",
}

LABEL_MAP: dict[int, str] = {
    0: "sadness",
    1: "joy",
    2: "love",
    3: "anger",
    4: "fear",
    5: "surprise",
}
EMOTION_ORDER = ["sadness", "joy", "love", "anger", "fear", "surprise"]
EMOTION_COLORS = {
    "sadness": "#3B82B6",
    "joy": "#E69F00",
    "love": "#CC79A7",
    "anger": "#D55E00",
    "fear": "#6A5ACD",
    "surprise": "#009E73",
}
SPLIT_COLORS = {
    "train": "#264653",
    "validation": "#2A9D8F",
    "test": "#E76F51",
}

# Pre-existing raw SHA-256 baselines from Phase 1 audit
EXPECTED_RAW_SHA256: dict[str, str] = {
    "training.csv": "9AF92BFF5ECF13E767CF61BCCE0C9E05B88CF175F57141B821686EBE8EBCCAB6",
    "validation.csv": "2374B76079E0FCBAF98CF139CE8223E2E2BB289BBB163B19EE48C8624F0F05C6",
    "test.csv": "265F29B7BE3D682A8BD137416064256AA7585CDD452C2C4E033477B881FB0E4F",
}

# ---------------------------------------------------------------------------
# Stateless, meaning-preserving text-cleaning rules
# ---------------------------------------------------------------------------

# Literal HTML tags (must start with letter or '/' so standalone '<' emoticons survive)
LITERAL_HTML_TAG_RE = re.compile(r"</?[a-zA-Z][^>]*>")
# Literal URLs (http://, https://, www.)
LITERAL_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)

# Stripped-punctuation HTML/URL artifacts observed in training.csv
STRIPPED_HTML_URL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bimg\s+(?:width\s+height\s+)?src\s+https?(?:\s+www)?\b", re.IGNORECASE), " <URL> "),
    (re.compile(r"\ba\s+(?:class\s+url\s+fn\s+n\s+)?href\s+https?(?:\s+www)?\b", re.IGNORECASE), " <URL> "),
    (re.compile(r"\bhref\s+https?(?:\s+www)?\b", re.IGNORECASE), " <URL> "),
    (re.compile(r"\b(?:rel\s+(?:nofollow|bookmark)|target\s+blank)\b", re.IGNORECASE), " "),
    (re.compile(r"\b(?:https?|www)\b", re.IGNORECASE), " <URL> "),
]
REPEATED_URL_TOKEN_RE = re.compile(r"(?:<URL>\s*){2,}")

# Stripped-punctuation HTML entity tokens (standalone words only; preserves words like 'camp')
STRIPPED_ENTITY_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bamp\b", re.IGNORECASE), "&"),
    (re.compile(r"\bnbsp\b", re.IGNORECASE), " "),
    (re.compile(r"\bquot\b", re.IGNORECASE), '"'),
    (re.compile(r"\blt\b", re.IGNORECASE), "<"),
    (re.compile(r"\bgt\b", re.IGNORECASE), ">"),
]

# SAFE, UNAMBIGUOUS contraction expansions only (preserves negation & original meaning)
# Includes: (a) standard apostrophe forms for future SMS inputs, (b) split forms,
# and (c) unambiguous merged forms observed in training.csv.
SAFE_CONTRACTION_MAP: dict[str, str] = {
    # Merged unambiguous forms
    "im": "i am",
    "ive": "i have",
    "youre": "you are",
    "theyre": "they are",
    "dont": "do not",
    "didnt": "did not",
    "doesnt": "does not",
    "cant": "cannot",
    "wont": "will not",
    "couldnt": "could not",
    "wouldnt": "would not",
    "shouldnt": "should not",
    "isnt": "is not",
    "arent": "are not",
    "wasnt": "was not",
    "werent": "were not",
    "havent": "have not",
    "hasnt": "has not",
    "hadnt": "had not",
    # Split unambiguous forms (artifact of apostrophe stripping)
    "i m": "i am",
    "i ve": "i have",
    "i ll": "i will",
    "we re": "we are",
    "we ve": "we have",
    "we ll": "we will",
    "you re": "you are",
    "you ve": "you have",
    "you ll": "you will",
    "they re": "they are",
    "they ve": "they have",
    "they ll": "they will",
    "he ll": "he will",
    "she ll": "she will",
    "let s": "let us",
    "don t": "do not",
    "didn t": "did not",
    "doesn t": "does not",
    "can t": "cannot",
    "won t": "will not",
    "couldn t": "could not",
    "wouldn t": "would not",
    "shouldn t": "should not",
    "isn t": "is not",
    "aren t": "are not",
    "wasn t": "was not",
    "weren t": "were not",
    "haven t": "have not",
    "hasn t": "has not",
    "hadn t": "had not",
    # Standard apostrophe forms (for production SMS parity; emojis/punctuation stay intact)
    "i'm": "i am",
    "i've": "i have",
    "i'll": "i will",
    "we're": "we are",
    "we've": "we have",
    "we'll": "we will",
    "you're": "you are",
    "you've": "you have",
    "you'll": "you will",
    "they're": "they are",
    "they've": "they have",
    "they'll": "they will",
    "he'll": "he will",
    "she'll": "she will",
    "let's": "let us",
    "don't": "do not",
    "didn't": "did not",
    "doesn't": "does not",
    "can't": "cannot",
    "won't": "will not",
    "couldn't": "could not",
    "wouldn't": "would not",
    "shouldn't": "should not",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "haven't": "have not",
    "hasn't": "has not",
    "hadn't": "had not",
}

# Precompile single case-preserving-free regex sorted longest-first
_CONTRACTION_KEYS_SORTED = sorted(SAFE_CONTRACTION_MAP.keys(), key=len, reverse=True)
SAFE_CONTRACTION_RE = re.compile(
    r"(?<![a-zA-Z0-9_])(" + "|".join(re.escape(k) for k in _CONTRACTION_KEYS_SORTED) + r")(?![a-zA-Z0-9_])",
    re.IGNORECASE,
)

# Explicitly EXCLUDED ambiguous tokens (kept untouched to avoid changing meaning!)
AMBIGUOUS_EXCLUDED_TOKENS: dict[str, str] = {
    "ill": "Ambiguous: 'i will' vs adjective 'ill' (sick) — e.g. 'finding out that i am not ill'.",
    "were": "Ambiguous: 'we are' vs past tense verb 'were'.",
    "well": "Ambiguous: 'we will' vs adverb/noun 'well'.",
    "hell": "Ambiguous: 'he will' vs noun 'hell'.",
    "shell": "Ambiguous: 'she will' vs noun 'shell'.",
    "wed": "Ambiguous: 'we would' vs verb 'wed'.",
    "id": "Ambiguous: 'i would' vs 'i had' vs noun 'ID'.",
    "its": "Ambiguous: 'it is' vs 'it has' vs possessive pronoun 'its'.",
    "i d": "Ambiguous: 'i would' vs 'i had' (e.g. 'i d just had a nightmare').",
    "it s": "Ambiguous: 'it is' vs 'it has'.",
    "he s": "Ambiguous: 'he is' vs 'he has'.",
    "she s": "Ambiguous: 'she is' vs 'she has'.",
    "that s": "Ambiguous: 'that is' vs 'that has'.",
    "there s": "Ambiguous: 'there is' vs 'there has'.",
    "what s": "Ambiguous: 'what is' vs 'what has'.",
    "who s": "Ambiguous: 'who is' vs 'who has'.",
    "thats": "Ambiguous: 'that is' vs 'that has'.",
    "whats": "Ambiguous: 'what is' vs 'what has'.",
    "hes": "Ambiguous: 'he is' vs 'he has'.",
    "shes": "Ambiguous: 'she is' vs 'she has'.",
    "aint": "Ambiguous dialectal negation: 'am not' / 'is not' / 'are not' / 'have not'.",
}

MULTI_WS_RE = re.compile(r"\s+")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def norm_key(text: str) -> str:
    """Canonical matching key for duplicate/conflict/overlap detection."""
    return MULTI_WS_RE.sub(" ", text.strip().lower())


def clean_text(text: str) -> tuple[str, dict[str, bool]]:
    """Apply stateless, meaning-preserving text cleaning.

    Preserves emojis, punctuation, stopwords, negation words, and ambiguous
    contractions. Returns ``(cleaned_text, flags_dict)``.
    """
    flags = {
        "literal_html_unescaped": False,
        "literal_html_tag_stripped": False,
        "literal_url_normalized": False,
        "stripped_html_url_normalized": False,
        "stripped_entity_normalized": False,
        "contraction_expanded": False,
    }
    s = text

    # 1. Decode literal HTML entities (e.g. &amp; -> &, &quot; -> ", &#39; -> ')
    unescaped = html.unescape(s)
    if unescaped != s:
        flags["literal_html_unescaped"] = True
        s = unescaped

    # 2. Strip literal HTML tags (<a href="...">, <b>, etc.)
    s_new = LITERAL_HTML_TAG_RE.sub(" ", s)
    if s_new != s:
        flags["literal_html_tag_stripped"] = True
        s = s_new

    # 3. Normalize literal URLs to <URL>
    s_new = LITERAL_URL_RE.sub(" <URL> ", s)
    if s_new != s:
        flags["literal_url_normalized"] = True
        s = s_new

    # 4. Normalize stripped-punctuation HTML/URL fragments observed in blog corpus
    for pat, repl in STRIPPED_HTML_URL_PATTERNS:
        s_new = pat.sub(repl, s)
        if s_new != s:
            flags["stripped_html_url_normalized"] = True
            s = s_new
    s = REPEATED_URL_TOKEN_RE.sub("<URL> ", s)

    # 5. Normalize standalone stripped HTML entity tokens (amp, nbsp, quot, lt, gt)
    for pat, repl in STRIPPED_ENTITY_MAP:
        s_new = pat.sub(repl, s)
        if s_new != s:
            flags["stripped_entity_normalized"] = True
            s = s_new

    # 6. Expand ONLY safe, unambiguous contractions (preserves negation & meaning)
    def _expand(match: re.Match[str]) -> str:
        raw_tok = match.group(0)
        expanded = SAFE_CONTRACTION_MAP[raw_tok.lower()]
        # Preserve leading capitalization if present (e.g., "I'm" -> "I am", "Don't" -> "Do not")
        if raw_tok[0].isupper() and not raw_tok.isupper():
            return expanded[0].upper() + expanded[1:]
        if raw_tok.isupper() and len(raw_tok) > 1:
            return expanded.upper()
        return expanded

    s_new = SAFE_CONTRACTION_RE.sub(_expand, s)
    if s_new != s:
        flags["contraction_expanded"] = True
        s = s_new

    # 7. Collapse extra whitespace while preserving punctuation & emojis
    s = MULTI_WS_RE.sub(" ", s).strip()
    return s, flags


def _log_removed_rows(
    log_rows: list[dict[str, Any]],
    df: pd.DataFrame,
    mask: pd.Series,
    reason: str,
    stage: str,
    detail_fn: Any = None,
) -> pd.DataFrame:
    """Append masked rows to ``log_rows`` and return remaining DataFrame."""
    removed = df.loc[mask]
    for row in removed.itertuples(index=False):
        detail = detail_fn(row) if detail_fn is not None else ""
        log_rows.append({
            "split": row.split,
            "raw_row_index": int(row.raw_row_index),
            "label": int(row.label),
            "label_name": LABEL_MAP[int(row.label)],
            "stage": stage,
            "removal_reason": reason,
            "detail": detail,
            "raw_text": row.raw_text,
            "cleaned_text": row.text,
        })
    return df.loc[~mask].copy()


def load_and_verify_raw() -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Load raw CSV files read-only and verify SHA-256 matches Phase 1 baseline."""
    splits: dict[str, pd.DataFrame] = {}
    hashes: dict[str, str] = {}
    for split_name, fname in RAW_SPLIT_FILES.items():
        path = RAW_DIR / fname
        h = sha256_file(path)
        expected = EXPECTED_RAW_SHA256[fname]
        if h != expected:
            raise RuntimeError(f"Raw file SHA-256 mismatch for {fname}: got {h}, expected {expected}")
        hashes[split_name] = h
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        df["split"] = split_name
        df["raw_row_index"] = np.arange(len(df), dtype=int)
        df["raw_text"] = df["text"]
        df["label"] = df["label"].astype(int)
        df["match_key"] = df["raw_text"].map(norm_key)
        splits[split_name] = df
    return splits, hashes


def compute_contraction_investigation(train_raw: pd.DataFrame) -> dict[str, Any]:
    """Quantify safe expanded vs. excluded ambiguous contraction tokens (training.csv ONLY)."""
    safe_hits: dict[str, int] = {}
    for tok in sorted(SAFE_CONTRACTION_MAP.keys()):
        if "'" in tok:
            continue
        cnt = int(train_raw["raw_text"].str.contains(
            r"(?<![a-zA-Z0-9_])" + re.escape(tok) + r"(?![a-zA-Z0-9_])",
            regex=True,
            case=False,
        ).sum())
        if cnt > 0:
            safe_hits[f"{tok} -> {SAFE_CONTRACTION_MAP[tok]}"] = cnt

    ambiguous_hits: list[dict[str, Any]] = []
    for tok, reason in AMBIGUOUS_EXCLUDED_TOKENS.items():
        cnt = int(train_raw["raw_text"].str.contains(
            r"(?<![a-zA-Z0-9_])" + re.escape(tok) + r"(?![a-zA-Z0-9_])",
            regex=True,
            case=False,
        ).sum())
        if cnt > 0:
            ambiguous_hits.append({"token": tok, "train_rows": cnt, "reason_kept_unchanged": reason})

    return {
        "scope": "training.csv ONLY (never tuned on test.csv)",
        "strategy": "Expand strictly unambiguous contractions (preserving negations & meaning); leave ambiguous tokens intact.",
        "stopwords_removed": False,
        "emojis_and_punctuation_preserved": True,
        "negation_words_preserved": True,
        "safe_expansions_observed": safe_hits,
        "ambiguous_tokens_excluded": ambiguous_hits,
    }


def apply_cleaning_to_split(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Apply stateless ``clean_text()`` row-by-row and record flag counts."""
    out = df.copy()
    cleaned_texts: list[str] = []
    flag_totals: dict[str, int] = {
        "rows_changed": 0,
        "literal_html_unescaped": 0,
        "literal_html_tag_stripped": 0,
        "literal_url_normalized": 0,
        "stripped_html_url_normalized": 0,
        "stripped_entity_normalized": 0,
        "contraction_expanded": 0,
    }
    for raw_t in out["raw_text"]:
        cleaned, flags = clean_text(raw_t)
        cleaned_texts.append(cleaned)
        if cleaned != raw_t:
            flag_totals["rows_changed"] += 1
        for k, v in flags.items():
            if v:
                flag_totals[k] += 1
    out["text"] = cleaned_texts
    out["match_key"] = out["text"].map(norm_key)
    return out, flag_totals


def run_split_hygiene_pass(
    splits: dict[str, pd.DataFrame],
    stage: str,
    removed_log: list[dict[str, Any]],
) -> tuple[dict[str, pd.DataFrame], dict[str, int]]:
    """Remove duplicates, conflicts, and cross-split overlaps from train & val (NEVER test)."""
    counts = {
        "exact_dup_train": 0,
        "exact_dup_validation": 0,
        "within_conflict_train": 0,
        "within_conflict_validation": 0,
        "test_overlap_train": 0,
        "test_overlap_validation": 0,
        "train_val_overlap_train": 0,
        "train_val_overlap_validation": 0,
    }

    train_df = splits["train"].copy()
    val_df = splits["validation"].copy()
    test_df = splits["test"].copy()  # NEVER filtered or reordered!

    # Step A: Remove exact (match_key, label) duplicates within train and validation
    for split_name, df_ref in (("train", train_df), ("validation", val_df)):
        dup_mask = df_ref.duplicated(subset=["match_key", "label"], keep="first")
        n_dup = int(dup_mask.sum())
        counts[f"exact_dup_{split_name}"] = n_dup
        if n_dup > 0:
            new_df = _log_removed_rows(
                removed_log,
                df_ref,
                dup_mask,
                reason="exact_duplicate_within_split",
                stage=stage,
                detail_fn=lambda r: "duplicate (text, label); first occurrence retained",
            )
            if split_name == "train":
                train_df = new_df
            else:
                val_df = new_df

    # Step B: Exclude ambiguous (conflicting-label) message groups within train and validation
    for split_name, df_ref in (("train", train_df), ("validation", val_df)):
        lbl_map = df_ref.groupby("match_key")["label"].apply(lambda s: sorted(set(s.tolist()))).to_dict()
        conflict_keys = {k for k, v in lbl_map.items() if len(v) > 1}
        conf_mask = df_ref["match_key"].isin(conflict_keys)
        n_conf = int(conf_mask.sum())
        counts[f"within_conflict_{split_name}"] = n_conf
        if n_conf > 0:
            new_df = _log_removed_rows(
                removed_log,
                df_ref,
                conf_mask,
                reason="conflicting_labels_within_split",
                stage=stage,
                detail_fn=lambda r, m=lbl_map: "labels=" + ",".join(LABEL_MAP[x] for x in m[r.match_key]),
            )
            if split_name == "train":
                train_df = new_df
            else:
                val_df = new_df

    # Step C: Preserve original test dataset; remove copies of test-overlapping messages from train & val
    test_keys = set(test_df["match_key"])
    test_lbl_map = test_df.groupby("match_key")["label"].apply(lambda s: sorted(set(s.tolist()))).to_dict()

    for split_name, df_ref in (("train", train_df), ("validation", val_df)):
        ov_mask = df_ref["match_key"].isin(test_keys)
        n_ov = int(ov_mask.sum())
        counts[f"test_overlap_{split_name}"] = n_ov
        if n_ov > 0:
            new_df = _log_removed_rows(
                removed_log,
                df_ref,
                ov_mask,
                reason="cross_split_overlap_with_test",
                stage=stage,
                detail_fn=lambda r: "test_label=" + ",".join(LABEL_MAP[x] for x in test_lbl_map[r.match_key]),
            )
            if split_name == "train":
                train_df = new_df
            else:
                val_df = new_df

    # Step D: Remove cross-split overlaps between train and validation
    # (If conflicting labels across train & val -> remove from both; if same label -> keep in train only)
    tr_keys = set(train_df["match_key"])
    va_keys = set(val_df["match_key"])
    tv_overlap_keys = tr_keys & va_keys
    if tv_overlap_keys:
        tr_lbls = train_df.groupby("match_key")["label"].apply(set).to_dict()
        va_lbls = val_df.groupby("match_key")["label"].apply(set).to_dict()
        tv_conflict_keys = {k for k in tv_overlap_keys if tr_lbls[k] != va_lbls[k]}
        tv_same_keys = tv_overlap_keys - tv_conflict_keys

        if tv_conflict_keys:
            m_tr = train_df["match_key"].isin(tv_conflict_keys)
            counts["train_val_overlap_train"] += int(m_tr.sum())
            train_df = _log_removed_rows(
                removed_log,
                train_df,
                m_tr,
                reason="cross_split_conflicting_overlap_train_val",
                stage=stage,
                detail_fn=lambda r: "val_label=" + ",".join(LABEL_MAP[x] for x in sorted(va_lbls[r.match_key])),
            )
            m_va = val_df["match_key"].isin(tv_conflict_keys)
            counts["train_val_overlap_validation"] += int(m_va.sum())
            val_df = _log_removed_rows(
                removed_log,
                val_df,
                m_va,
                reason="cross_split_conflicting_overlap_train_val",
                stage=stage,
                detail_fn=lambda r: "train_label=" + ",".join(LABEL_MAP[x] for x in sorted(tr_lbls[r.match_key])),
            )
        if tv_same_keys:
            m_va_same = val_df["match_key"].isin(tv_same_keys)
            counts["train_val_overlap_validation"] += int(m_va_same.sum())
            val_df = _log_removed_rows(
                removed_log,
                val_df,
                m_va_same,
                reason="cross_split_duplicate_overlap_train_val",
                stage=stage,
                detail_fn=lambda r: "retained in train; removed from validation",
            )

    return {"train": train_df, "validation": val_df, "test": test_df}, counts


def configure_plot_style() -> None:
    sns.set_theme(style="whitegrid", context="notebook")
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "#FAFAFA",
        "axes.edgecolor": "#CCCCCC",
        "axes.linewidth": 0.8,
        "axes.titlesize": 12.2,
        "axes.titleweight": "bold",
        "axes.labelsize": 10.5,
        "font.family": "DejaVu Sans",
        "savefig.dpi": 220,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.18,
    })


def plot_final_class_distribution(
    raw_splits: dict[str, pd.DataFrame],
    clean_splits: dict[str, pd.DataFrame],
    out_path: Path,
) -> None:
    """Plot final cleaned class distribution and raw-vs-clean deltas."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.4, 5.2), gridspec_kw={"width_ratios": [1.1, 1.05]})

    y = np.arange(len(EMOTION_ORDER))
    tr_clean_cnts = [int((clean_splits["train"]["label"] == i).sum()) for i in range(6)]
    order_idx = np.argsort(tr_clean_cnts)[::-1]
    ordered_emos = [EMOTION_ORDER[i] for i in order_idx]
    ordered_cnts = [tr_clean_cnts[i] for i in order_idx]
    ordered_ids = [int(i) for i in order_idx]
    tr_total = len(clean_splits["train"])
    ordered_pcts = [100.0 * c / tr_total for c in ordered_cnts]

    ax1.barh(y, ordered_cnts, color=[EMOTION_COLORS[e] for e in ordered_emos], height=0.62)
    ax1.invert_yaxis()
    for pos, (c, p, lid) in enumerate(zip(ordered_cnts, ordered_pcts, ordered_ids)):
        removed = int((raw_splits["train"]["label"] == lid).sum()) - c
        ax1.text(c + 80, pos, f"{c:,} ({p:.2f}%)  [−{removed}]", va="center", ha="left", fontsize=8.8, fontweight="bold")
    ax1.set_yticks(y)
    ax1.set_yticklabels([f"{e.title()} (id={lid})" for e, lid in zip(ordered_emos, ordered_ids)])
    ax1.set_xlabel("Cleaned Training Row Count")
    ax1.set_xlim(0, max(ordered_cnts) * 1.38)
    ax1.set_title(f"train_clean.csv Class Distribution (n={tr_total:,})")
    ax1.xaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))

    ratio = max(ordered_cnts) / min(ordered_cnts)
    ax1.text(
        0.97, 0.08,
        f"Max/Min Ratio: {ratio:.2f}×\nRemoved total: {len(raw_splits['train']) - tr_total}",
        transform=ax1.transAxes, ha="right", va="bottom", fontsize=8.7,
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#FFFBEB", "edgecolor": "#D97706"},
    )

    h = 0.25
    tr_pct = [100.0 * (clean_splits["train"]["label"] == lid).sum() / len(clean_splits["train"]) for lid in ordered_ids]
    va_pct = [100.0 * (clean_splits["validation"]["label"] == lid).sum() / len(clean_splits["validation"]) for lid in ordered_ids]
    te_pct = [100.0 * (clean_splits["test"]["label"] == lid).sum() / len(clean_splits["test"]) for lid in ordered_ids]

    ax2.barh(y - h, tr_pct, height=h, color=SPLIT_COLORS["train"], label=f"Train (n={len(clean_splits['train']):,})")
    ax2.barh(y, va_pct, height=h, color=SPLIT_COLORS["validation"], label=f"Validation (n={len(clean_splits['validation']):,})")
    ax2.barh(y + h, te_pct, height=h, color=SPLIT_COLORS["test"], label=f"Test (n={len(clean_splits['test']):,}, preserved)")
    ax2.invert_yaxis()
    ax2.set_yticks(y)
    ax2.set_yticklabels([e.title() for e in ordered_emos])
    ax2.set_xlabel("Share Within Cleaned Split (%)")
    ax2.set_xlim(0, max(tr_pct + va_pct + te_pct) * 1.15)
    ax2.set_title("Class Shares Across Cleaned Splits")
    ax2.legend(loc="lower right", frameon=True, fontsize=8.4)

    fig.suptitle(
        "EMOTIS Final Class Distribution After Leakage-Safe Preprocessing",
        fontsize=13.4, fontweight="bold", y=1.03,
    )
    sns.despine(fig=fig)
    fig.savefig(out_path)
    plt.close(fig)


def plot_final_split_distribution(
    raw_splits: dict[str, pd.DataFrame],
    clean_splits: dict[str, pd.DataFrame],
    out_path: Path,
) -> None:
    """Plot raw vs cleaned row counts and ACTUAL final split percentages."""
    splits = ["train", "validation", "test"]
    labels = ["Train", "Validation", "Test\n(preserved)"]
    raw_cnts = [len(raw_splits[s]) for s in splits]
    clean_cnts = [len(clean_splits[s]) for s in splits]
    raw_total = sum(raw_cnts)
    clean_total = sum(clean_cnts)
    raw_pcts = [100.0 * c / raw_total for c in raw_cnts]
    clean_pcts = [100.0 * c / clean_total for c in clean_cnts]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0), gridspec_kw={"width_ratios": [1.1, 1.05]})
    x = np.arange(len(splits))
    bw = 0.34

    b1 = ax1.bar(x - bw / 2, raw_cnts, width=bw, color="#CBD5E1", edgecolor="#64748B", label=f"Raw (n={raw_total:,})")
    b2 = ax1.bar(x + bw / 2, clean_cnts, width=bw, color=[SPLIT_COLORS[s] for s in splits], label=f"Cleaned (n={clean_total:,})")
    for b, rc, cc in zip(b2, raw_cnts, clean_cnts):
        diff = rc - cc
        note = f" (−{diff})" if diff > 0 else " (0)"
        ax1.text(b.get_x() + b.get_width() / 2, cc + 260, f"{cc:,}\n{note.strip()}", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    for b in b1:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 260, f"{int(b.get_height()):,}", ha="center", va="bottom", fontsize=8.2, color="#475569")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_ylabel("Row Count")
    ax1.set_ylim(0, max(raw_cnts) * 1.18)
    ax1.set_title("Raw vs. Cleaned Row Counts")
    ax1.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax1.legend(loc="upper right", frameon=True, fontsize=8.6)

    b3 = ax2.bar(x - bw / 2, raw_pcts, width=bw, color="#CBD5E1", edgecolor="#64748B", label="Original (80.00 : 10.00 : 10.00)")
    b4 = ax2.bar(
        x + bw / 2,
        clean_pcts,
        width=bw,
        color="#264653",
        label=f"Cleaned ({clean_pcts[0]:.2f} : {clean_pcts[1]:.2f} : {clean_pcts[2]:.2f})",
    )
    for b in b3:
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.3, f"{b.get_height():.2f}%", ha="center", va="bottom", fontsize=8.0, color="#475569")
    for b in b4:
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.3, f"{b.get_height():.2f}%", ha="center", va="bottom", fontsize=8.4, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)
    ax2.set_ylabel("Share of Dataset (%)")
    ax2.set_ylim(0, 96)
    ax2.set_title("Original vs. Actual Cleaned Split Percentages")
    ax2.legend(loc="upper right", frameon=True, fontsize=8.1)

    fig.suptitle(
        f"EMOTIS Split Proportions — Cleaned Total: {clean_total:,} Rows (Removed: {raw_total - clean_total} from Train/Val)",
        fontsize=13.2, fontweight="bold", y=1.03,
    )
    sns.despine(fig=fig)
    fig.savefig(out_path)
    plt.close(fig)


def write_preprocessing_markdown(report: dict[str, Any], out_path: Path) -> None:
    """Render concise, evidence-backed Markdown preprocessing report."""
    sp = report["split_summary"]
    rem = report["removal_summary"]
    ci = report["contraction_investigation"]

    lines = [
        "# EMOTIS — Leakage-Safe Preprocessing Report",
        "",
        f"> Generated: `{report['generated_at_utc']}`  ",
        f"> Raw files modified: **`{report['raw_files_modified']}`** (SHA-256 verified)  ",
        f"> Test dataset rows preserved: **`{sp['test']['clean_rows']:,} / {sp['test']['raw_rows']:,}`** (`100%` of original test rows & labels retained)",
        "",
        "## 1. Final Dataset Sizes & Actual Split Percentages",
        "",
        f"> **Note:** The original raw dataset was exactly `80.00 : 10.00 : 10.00` (`20,000` rows). After removing `{rem['total_removed']}` rows from `training` and `validation` (zero removed from `test`), the **actual cleaned ratio is `{report['actual_clean_ratio_string']}`** (`{sp['total_clean_rows']:,}` rows).",
        "",
        "| Split | Output File | Raw Rows | Removed | Clean Rows | Raw % | Actual Clean % | Delta (pp) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in ("train", "validation", "test"):
        info = sp[s]
        lines.append(
            f"| `{s}` | `ml/data/processed/{OUTPUT_SPLIT_FILES[s]}` | {info['raw_rows']:,} | "
            f"{info['removed_rows']:,} | **{info['clean_rows']:,}** | {info['raw_pct']:.2f}% | "
            f"**{info['clean_pct']:.4f}%** | {info['delta_pct_points']:+.4f} |"
        )
    lines.append(
        f"| **Total** | — | **{sp['total_raw_rows']:,}** | **{rem['total_removed']:,}** | "
        f"**{sp['total_clean_rows']:,}** | 100.00% | 100.0000% | 0.0000 |"
    )

    lines += [
        "",
        "## 2. Removal Breakdown (Logged in `reports/records_removed.csv`)",
        "",
        "| Stage | Removal Reason | Train | Validation | Test | Total |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in rem["by_stage_and_reason"]:
        lines.append(
            f"| `{row['stage']}` | `{row['removal_reason']}` | {row['train']} | "
            f"{row['validation']} | {row['test']} | **{row['total']}** |"
        )

    lines += [
        "",
        "## 3. Stateless Text Cleaning Summary",
        "",
        "| Split | Rows Changed | Literal HTML Unescaped | Literal Tags Stripped | Literal URLs → `<URL>` | Stripped HTML/URL → `<URL>` | Stripped Entities (`amp`/`lt`/`gt`) | Safe Contractions Expanded |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in ("train", "validation", "test"):
        c = report["text_cleaning_stats"][s]
        lines.append(
            f"| `{s}` | {c['rows_changed']:,} | {c['literal_html_unescaped']} | "
            f"{c['literal_html_tag_stripped']} | {c['literal_url_normalized']} | "
            f"{c['stripped_html_url_normalized']} | {c['stripped_entity_normalized']} | "
            f"{c['contraction_expanded']:,} |"
        )

    lines += [
        "",
        "- **Stopwords removed**: `False`",
        "- **Emojis & punctuation preserved**: `True`",
        "- **Negation words preserved (and expanded explicitly from `don't`/`dont`/`didnt`/etc.)**: `True`",
        "",
        "## 4. Contraction Normalization Investigation (`training.csv` Only)",
        "",
        "Only **unambiguous** merged and split contractions were expanded (e.g., `im` → `i am`, `dont` → `do not`, `cant` → `cannot`, `i m` → `i am`, `didn t` → `did not`). Ambiguous tokens were intentionally kept untouched to avoid changing original meaning (e.g., `'finding out that i am not ill'` must never become `'i am not i will'`).",
        "",
        "| Excluded Ambiguous Token | Train Rows | Reason Kept Unchanged |",
        "| --- | ---: | --- |",
    ]
    for item in ci["ambiguous_tokens_excluded"]:
        lines.append(f"| `{item['token']}` | {item['train_rows']:,} | {item['reason_kept_unchanged']} |")

    lines += [
        "",
        "## 5. Final Class Distribution",
        "",
        "| Label | Emotion | Train Clean (%) | Validation Clean (%) | Test Clean (%) | Combined Clean (%) |",
        "| ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    for lbl in range(6):
        emo = LABEL_MAP[lbl]
        tr = report["final_class_distribution"]["train"][str(lbl)]
        va = report["final_class_distribution"]["validation"][str(lbl)]
        te = report["final_class_distribution"]["test"][str(lbl)]
        co = report["final_class_distribution"]["combined"][str(lbl)]
        lines.append(
            f"| `{lbl}` | `{emo}` | {tr['count']:,} ({tr['pct']:.2f}%) | "
            f"{va['count']:,} ({va['pct']:.2f}%) | {te['count']:,} ({te['pct']:.2f}%) | "
            f"{co['count']:,} ({co['pct']:.2f}%) |"
        )

    lines += [
        "",
        f"- **Final Train Imbalance Ratio (`joy` / `surprise`)**: **`{report['final_imbalance_ratio_train']:.4f}×`**",
        "",
        "## 6. Post-Preprocessing Integrity Checks",
        "",
    ]
    for k, v in report["post_checks"].items():
        lines.append(f"- `{k}`: **`{v}`**")

    lines += [
        "",
        "## 7. Representative Before/After Cleaning Examples (`training.csv` Only)",
        "",
    ]
    for ex in report["sample_cleaning_diffs_train_only"][:8]:
        lines += [
            f"- **Before:** `{ex['raw_text']}`",
            f"  **After:**  `{ex['cleaned_text']}`",
        ]

    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def run_preprocessing() -> dict[str, Any]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    raw_splits, raw_hashes = load_and_verify_raw()
    contraction_investigation = compute_contraction_investigation(raw_splits["train"])
    removed_log: list[dict[str, Any]] = []

    # 1. Hygiene pass on RAW text (pre-cleaning)
    stage1_splits, stage1_counts = run_split_hygiene_pass(raw_splits, "pre_cleaning", removed_log)

    # 2. Stateless, meaning-preserving text cleaning across all three splits
    cleaned_splits: dict[str, pd.DataFrame] = {}
    text_cleaning_stats: dict[str, dict[str, int]] = {}
    for split_name in ("train", "validation", "test"):
        cleaned_df, stats = apply_cleaning_to_split(stage1_splits[split_name])
        cleaned_splits[split_name] = cleaned_df
        text_cleaning_stats[split_name] = stats

    # 3. Second hygiene pass on CLEANED text (catches any newly colliding pairs after normalization!)
    final_splits, stage2_counts = run_split_hygiene_pass(cleaned_splits, "post_cleaning", removed_log)

    # Save cleaned CSV files (preserving standard ['text', 'label'] schema)
    for split_name, out_name in OUTPUT_SPLIT_FILES.items():
        out_df = final_splits[split_name][["text", "label"]].reset_index(drop=True)
        out_df.to_csv(PROCESSED_DIR / out_name, index=False, encoding="utf-8")

    # Save removed records audit CSV
    rem_df = pd.DataFrame(
        removed_log,
        columns=[
            "split",
            "raw_row_index",
            "label",
            "label_name",
            "stage",
            "removal_reason",
            "detail",
            "raw_text",
            "cleaned_text",
        ],
    )
    rem_df.to_csv(REPORTS_DIR / "records_removed.csv", index=False, encoding="utf-8")

    # Build removal breakdown table
    by_stage_reason: list[dict[str, Any]] = []
    if not rem_df.empty:
        grp = rem_df.groupby(["stage", "removal_reason", "split"]).size().unstack(fill_value=0)
        for (stage, reason), row in grp.iterrows():
            tr_c = int(row.get("train", 0))
            va_c = int(row.get("validation", 0))
            te_c = int(row.get("test", 0))
            by_stage_reason.append({
                "stage": stage,
                "removal_reason": reason,
                "train": tr_c,
                "validation": va_c,
                "test": te_c,
                "total": tr_c + va_c + te_c,
            })

    # Split summary with exact final percentages (NOT claiming 80:10:10!)
    total_raw = sum(len(raw_splits[s]) for s in ("train", "validation", "test"))
    total_clean = sum(len(final_splits[s]) for s in ("train", "validation", "test"))
    split_summary: dict[str, Any] = {
        "total_raw_rows": total_raw,
        "total_clean_rows": total_clean,
    }
    for s in ("train", "validation", "test"):
        r_n = len(raw_splits[s])
        c_n = len(final_splits[s])
        r_pct = 100.0 * r_n / total_raw
        c_pct = 100.0 * c_n / total_clean
        split_summary[s] = {
            "raw_rows": r_n,
            "removed_rows": r_n - c_n,
            "clean_rows": c_n,
            "raw_pct": round(r_pct, 4),
            "clean_pct": round(c_pct, 4),
            "delta_pct_points": round(c_pct - r_pct, 4),
        }

    actual_ratio_str = ":".join(f"{split_summary[s]['clean_pct']:.2f}" for s in ("train", "validation", "test"))

    # Final class distributions
    combined_clean = pd.concat(list(final_splits.values()), ignore_index=True)
    final_class_dist: dict[str, Any] = {}
    for name, df in list(final_splits.items()) + [("combined", combined_clean)]:
        n = len(df)
        final_class_dist[name] = {
            str(lbl): {
                "emotion": LABEL_MAP[lbl],
                "count": int((df["label"] == lbl).sum()),
                "pct": round(100.0 * int((df["label"] == lbl).sum()) / n, 4),
            }
            for lbl in range(6)
        }
    tr_counts = [final_class_dist["train"][str(i)]["count"] for i in range(6)]
    final_imb_ratio = round(max(tr_counts) / min(tr_counts), 4)

    # Sample before/after cleaning diffs strictly from training.csv (for readability)
    tr_clean_df = final_splits["train"]
    diff_df = tr_clean_df[tr_clean_df["text"] != tr_clean_df["raw_text"]]
    html_diff = diff_df[diff_df["raw_text"].str.contains(r"\b(?:href|http|amp|lt|gt)\b", regex=True, case=False)].head(4)
    cont_diff = diff_df[~diff_df.index.isin(html_diff.index)].head(4)
    sample_diffs = [
        {"raw_text": r.raw_text, "cleaned_text": r.text}
        for r in pd.concat([html_diff, cont_diff]).itertuples(index=False)
    ]

    # Verify post-conditions & raw file immutability
    tr_keys = set(final_splits["train"]["match_key"])
    va_keys = set(final_splits["validation"]["match_key"])
    te_keys = set(final_splits["test"]["match_key"])
    raw_unchanged = all(
        sha256_file(RAW_DIR / RAW_SPLIT_FILES[s]) == raw_hashes[s]
        for s in ("train", "validation", "test")
    )
    post_checks = {
        "raw_files_sha256_unchanged": raw_unchanged,
        "test_row_count_preserved": len(final_splits["test"]) == len(raw_splits["test"]),
        "test_labels_identical_order": bool((final_splits["test"]["label"].to_numpy() == raw_splits["test"]["label"].to_numpy()).all()),
        "all_6_labels_present_train": sorted(final_splits["train"]["label"].unique().tolist()) == list(range(6)),
        "all_6_labels_present_validation": sorted(final_splits["validation"]["label"].unique().tolist()) == list(range(6)),
        "all_6_labels_present_test": sorted(final_splits["test"]["label"].unique().tolist()) == list(range(6)),
        "zero_empty_cleaned_texts": all(int((final_splits[s]["text"].str.strip() == "").sum()) == 0 for s in ("train", "validation", "test")),
        "zero_exact_dups_train": int(final_splits["train"].duplicated(subset=["match_key", "label"]).sum()) == 0,
        "zero_exact_dups_validation": int(final_splits["validation"].duplicated(subset=["match_key", "label"]).sum()) == 0,
        "zero_label_conflicts_train": int((final_splits["train"].groupby("match_key")["label"].nunique() > 1).sum()) == 0,
        "zero_label_conflicts_validation": int((final_splits["validation"].groupby("match_key")["label"].nunique() > 1).sum()) == 0,
        "zero_overlap_train_validation": len(tr_keys & va_keys) == 0,
        "zero_overlap_train_test": len(tr_keys & te_keys) == 0,
        "zero_overlap_validation_test": len(va_keys & te_keys) == 0,
    }

    # Generate required visualizations directly in reports/
    plot_final_class_distribution(raw_splits, final_splits, REPORTS_DIR / "final_class_distribution.png")
    plot_final_split_distribution(raw_splits, final_splits, REPORTS_DIR / "final_split_distribution.png")

    report: dict[str, Any] = {
        "project": "EMOTIS — SMS Emotion Analyzer",
        "phase": "Leakage-Safe Data Preprocessing",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_files_modified": not raw_unchanged,
        "raw_sha256_baselines": raw_hashes,
        "original_ratio_string": "80.00:10.00:10.00",
        "actual_clean_ratio_string": actual_ratio_str,
        "exact_80_10_10_retained": all(abs(split_summary[s]["delta_pct_points"]) < 1e-6 for s in ("train", "validation", "test")),
        "split_summary": split_summary,
        "removal_summary": {
            "total_removed": int(len(rem_df)),
            "pre_cleaning_counts": stage1_counts,
            "post_cleaning_counts": stage2_counts,
            "by_stage_and_reason": by_stage_reason,
        },
        "text_cleaning_stats": text_cleaning_stats,
        "contraction_investigation": contraction_investigation,
        "final_class_distribution": final_class_dist,
        "final_imbalance_ratio_train": final_imb_ratio,
        "sample_cleaning_diffs_train_only": sample_diffs,
        "post_checks": post_checks,
        "outputs": {
            "train_clean": "ml/data/processed/train_clean.csv",
            "validation_clean": "ml/data/processed/validation_clean.csv",
            "test_clean": "ml/data/processed/test_clean.csv",
            "records_removed": "reports/records_removed.csv",
            "final_class_distribution_plot": "reports/final_class_distribution.png",
            "final_split_distribution_plot": "reports/final_split_distribution.png",
        },
    }

    (REPORTS_DIR / "preprocessing_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_preprocessing_markdown(report, REPORTS_DIR / "preprocessing_report.md")

    failed = [k for k, v in post_checks.items() if not v]
    if failed:
        raise RuntimeError(f"Post-preprocessing checks failed: {failed}")
    return report


if __name__ == "__main__":
    res = run_preprocessing()
    ss = res["split_summary"]
    print(
        f"[PREPROCESSING COMPLETE] Clean total: {ss['total_clean_rows']:,} / {ss['total_raw_rows']:,} "
        f"(removed: {res['removal_summary']['total_removed']})"
    )
    print(
        f"  train={ss['train']['clean_rows']:,} ({ss['train']['clean_pct']:.4f}%) | "
        f"val={ss['validation']['clean_rows']:,} ({ss['validation']['clean_pct']:.4f}%) | "
        f"test={ss['test']['clean_rows']:,} ({ss['test']['clean_pct']:.4f}%)"
    )
    print(f"  Actual clean ratio: {res['actual_clean_ratio_string']} (original: 80.00:10.00:10.00)")
    print(f"  Post-cleaning extra removals: {sum(res['removal_summary']['post_cleaning_counts'].values())}")
    print(f"  All {len(res['post_checks'])}/{len(res['post_checks'])} post-checks PASSED.")
