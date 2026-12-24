"""Phase 2: Comprehensive Exploratory Data Analysis (EDA) for EMOTIS.

Consumes read-only CSV files from ``ml/data/raw/`` and Phase 1 audit output,
separates audit-only cross-split integrity checks from strictly training-only
linguistic analysis (zero test leakage into modeling insights), generates
publication-grade charts inside ``reports/figures/``, and writes structured
summaries to ``reports/eda_summary.json`` and ``reports/eda_report.md``.
"""

from __future__ import annotations

import json
import re
from collections import Counter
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
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer

try:
    from ml.preprocessing.dataset_audit import (
        CANDIDATE_LABEL_MAP,
        REPORTS_DIR,
        load_raw_splits,
        run_audit,
    )
except ImportError:
    from dataset_audit import (
        CANDIDATE_LABEL_MAP,
        REPORTS_DIR,
        load_raw_splits,
        run_audit,
    )

FIGURES_DIR = REPORTS_DIR / "figures"

# Cohesive colorblind-safe Okabe-Ito inspired palette for the 6 emotions
EMOTION_ORDER = ["sadness", "joy", "love", "anger", "fear", "surprise"]
EMOTION_COLORS: dict[str, str] = {
    "sadness": "#3B82B6",
    "joy": "#E69F00",
    "love": "#CC79A7",
    "anger": "#D55E00",
    "fear": "#6A5ACD",
    "surprise": "#009E73",
}
SPLIT_COLORS: dict[str, str] = {
    "train": "#264653",
    "validation": "#2A9D8F",
    "test": "#E76F51",
}

# Common English contractions stripped of apostrophes or split by spaces in emotion corpora
SPLIT_CONTRACTION_RE = re.compile(r"\b(?:i m|don t|can t|won t|didn t|doesn t|isn t|aren t|wasn t|weren t|haven t|hasn t|hadn t|wouldn t|couldn t|shouldn t|it s|that s|he s|she s|we re|they re|you re|i ve|i ll|i d)\b", re.I)
MERGED_CONTRACTION_RE = re.compile(r"\b(?:im|dont|cant|wont|didnt|doesnt|isnt|arent|wasnt|werent|havent|hasnt|hadnt|wouldnt|couldnt|shouldnt|ive|youre|theyre|were|thats)\b", re.I)
URL_RE = re.compile(r"(?:https?://\S+|www\.\S+)", re.I)
HTML_RE = re.compile(r"<[^>]+>|&[a-z]+;", re.I)
STRIPPED_URL_HTML_RE = re.compile(r"\b(?:href|https?|www|nofollow)\b", re.I)
STRIPPED_HTML_ENTITY_RE = re.compile(r"\b(?:nbsp|quot|amp)\b", re.I)
NON_ASCII_RE = re.compile(r"[^\x00-\x7F]")
DIGIT_RE = re.compile(r"\d")
UPPER_RE = re.compile(r"[A-Z]")
PUNCT_RE = re.compile(r"[^\w\s]")
REPEATED_CHAR_RE = re.compile(r"(.)\1{2,}")


def configure_style() -> None:
    """Apply clean, publication-quality Matplotlib/Seaborn styling."""
    sns.set_theme(style="whitegrid", context="notebook")
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "#FAFAFA",
        "axes.edgecolor": "#CCCCCC",
        "axes.linewidth": 0.8,
        "axes.titlesize": 12.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10.5,
        "grid.color": "#E5E5E5",
        "grid.linewidth": 0.7,
        "font.family": "DejaVu Sans",
        "savefig.dpi": 220,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.18,
    })


def compute_length_stats(df: pd.DataFrame) -> dict[str, Any]:
    """Compute character and whitespace-token length statistics."""
    char_len = df["text"].str.len()
    word_len = df["text"].str.split().str.len()

    def summarize(series: pd.Series) -> dict[str, float]:
        q = series.quantile([0.0, 0.05, 0.25, 0.5, 0.75, 0.90, 0.95, 0.99, 1.0])
        return {
            "min": int(q.loc[0.0]),
            "p05": round(float(q.loc[0.05]), 2),
            "p25": round(float(q.loc[0.25]), 2),
            "median": round(float(q.loc[0.5]), 2),
            "mean": round(float(series.mean()), 2),
            "std": round(float(series.std(ddof=1)), 2),
            "p75": round(float(q.loc[0.75]), 2),
            "p90": round(float(q.loc[0.90]), 2),
            "p95": round(float(q.loc[0.95]), 2),
            "p99": round(float(q.loc[0.99]), 2),
            "max": int(q.loc[1.0]),
        }

    per_class: dict[str, Any] = {}
    for emo in EMOTION_ORDER:
        sub = df[df["emotion"] == emo]
        per_class[emo] = {
            "count": int(len(sub)),
            "word_count_median": round(float(sub["word_count"].median()), 2),
            "word_count_mean": round(float(sub["word_count"].mean()), 2),
            "word_count_p95": round(float(sub["word_count"].quantile(0.95)), 2),
            "word_count_max": int(sub["word_count"].max()),
            "char_count_mean": round(float(sub["char_count"].mean()), 2),
        }

    return {
        "char_count": summarize(char_len),
        "word_count": summarize(word_len),
        "very_short_le_3_words": int((word_len <= 3).sum()),
        "very_long_ge_50_words": int((word_len >= 50).sum()),
        "by_emotion": per_class,
    }


def compute_training_lexical_analysis(train_df: pd.DataFrame) -> dict[str, Any]:
    """Compute vocabulary, n-grams, Zipf stats, and text-noise artifacts (TRAIN ONLY)."""
    texts = train_df["text"].tolist()

    # Raw whitespace token stats
    all_tokens = [tok for txt in texts for tok in txt.split()]
    token_counts = Counter(all_tokens)
    total_tokens = len(all_tokens)
    vocab_size = len(token_counts)
    hapax = sum(1 for _, c in token_counts.items() if c == 1)
    freq_ge_2 = sum(1 for _, c in token_counts.items() if c >= 2)
    freq_ge_5 = sum(1 for _, c in token_counts.items() if c >= 5)

    # Top unigrams & bigrams (with English stopwords removed for interpretability)
    uni_vec = CountVectorizer(stop_words="english", token_pattern=r"(?u)\b[a-z]{2,}\b", min_df=2)
    X_uni = uni_vec.fit_transform(texts)
    uni_sums = np.asarray(X_uni.sum(axis=0)).ravel()
    uni_terms = np.array(uni_vec.get_feature_names_out())
    uni_idx = np.argsort(uni_sums)[::-1][:25]
    top_unigrams = [{"term": str(uni_terms[i]), "count": int(uni_sums[i])} for i in uni_idx]

    bi_vec = CountVectorizer(ngram_range=(2, 2), stop_words="english", token_pattern=r"(?u)\b[a-z]{2,}\b", min_df=3)
    X_bi = bi_vec.fit_transform(texts)
    bi_sums = np.asarray(X_bi.sum(axis=0)).ravel()
    bi_terms = np.array(bi_vec.get_feature_names_out())
    bi_idx = np.argsort(bi_sums)[::-1][:25]
    top_bigrams = [{"term": str(bi_terms[i]), "count": int(bi_sums[i])} for i in bi_idx]

    # Top raw unigrams (including stopwords, to verify corpus preprocessing state)
    top_raw_tokens = [{"term": tok, "count": cnt} for tok, cnt in token_counts.most_common(15)]

    # Text artifacts / preprocessing characteristics (training.csv ONLY)
    n = len(train_df)
    checks = {
        "contains_uppercase": int(train_df["text"].str.contains(UPPER_RE).sum()),
        "contains_digits": int(train_df["text"].str.contains(DIGIT_RE).sum()),
        "contains_punctuation": int(train_df["text"].str.contains(PUNCT_RE).sum()),
        "contains_urls": int(train_df["text"].str.contains(URL_RE).sum()),
        "contains_html_or_entities": int(train_df["text"].str.contains(HTML_RE).sum()),
        "contains_stripped_url_html_tokens": int(train_df["text"].str.contains(STRIPPED_URL_HTML_RE).sum()),
        "contains_stripped_html_entities": int(train_df["text"].str.contains(STRIPPED_HTML_ENTITY_RE).sum()),
        "contains_non_ascii": int(train_df["text"].str.contains(NON_ASCII_RE).sum()),
        "contains_repeated_chars_3plus": int(train_df["text"].map(lambda s: bool(REPEATED_CHAR_RE.search(s))).sum()),
        "contains_split_contractions_e_g_i_m": int(train_df["text"].str.contains(SPLIT_CONTRACTION_RE).sum()),
        "contains_merged_contractions_e_g_im": int(train_df["text"].str.contains(MERGED_CONTRACTION_RE).sum()),
        "contains_apostrophe": int(train_df["text"].str.contains("'", regex=False).sum()),
        "contains_feel_or_feeling": int(train_df["text"].str.contains(r"\bfeel(?:s|ing|ings)?\b", regex=True).sum()),
    }
    artifacts = {
        k: {"count": v, "pct": round(100.0 * v / n, 3)}
        for k, v in checks.items()
    }

    # Check SMS-like characteristics: lowercase, stripped punctuation, length
    return {
        "scope": "training.csv ONLY",
        "total_tokens": total_tokens,
        "unique_vocab_size": vocab_size,
        "type_token_ratio": round(vocab_size / total_tokens, 5) if total_tokens else 0.0,
        "hapax_legomena_count": hapax,
        "hapax_legomena_pct_of_vocab": round(100.0 * hapax / vocab_size, 2) if vocab_size else 0.0,
        "tokens_freq_ge_2": freq_ge_2,
        "tokens_freq_ge_5": freq_ge_5,
        "top_raw_tokens_with_stopwords": top_raw_tokens,
        "top_unigrams_no_stopwords": top_unigrams,
        "top_bigrams_no_stopwords": top_bigrams,
        "text_artifacts_and_patterns": artifacts,
        "all_token_frequencies_sorted": [cnt for _, cnt in token_counts.most_common()],
    }


def plot_01_split_proportions(audit: dict[str, Any], out_path: Path) -> None:
    """Plot actual vs target 80:10:10 split sizes and duplicate composition."""
    splits = ["train", "validation", "test"]
    labels = ["Training\n(training.csv)", "Validation\n(validation.csv)", "Test\n(test.csv)"]
    counts = [audit["split_proportions"]["by_split"][s]["row_count"] for s in splits]
    actual_pct = [audit["split_proportions"]["by_split"][s]["actual_pct"] for s in splits]
    target_pct = [audit["split_proportions"]["by_split"][s]["target_pct"] for s in splits]
    unique_counts = [audit["duplicates_within_split"][s]["unique_normalized_texts"] for s in splits]
    dup_extras = [c - u for c, u in zip(counts, unique_counts)]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.9), gridspec_kw={"width_ratios": [1.15, 1.0]})

    x = np.arange(len(splits))
    w = 0.56
    ax1.bar(x, unique_counts, width=w, color=[SPLIT_COLORS[s] for s in splits], label="Unique normalized texts")
    ax1.bar(x, dup_extras, width=w, bottom=unique_counts, color="#E9C46A", edgecolor="#B58900", hatch="//", label="Duplicate rows (within split)")

    for i, (c, u, d, p) in enumerate(zip(counts, unique_counts, dup_extras, actual_pct)):
        dup_note = f"\n(+{d} dup{'s' if d != 1 else ''})" if d > 0 else "\n(0 dups)"
        ax1.text(i, c + 380, f"{c:,} ({p:.1f}%){dup_note}", ha="center", va="bottom", fontsize=9.2, fontweight="bold")

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_ylabel("Number of Rows")
    ax1.set_ylim(0, max(counts) * 1.19)
    ax1.set_title("Row Counts & Within-Split Uniqueness")
    ax1.legend(loc="upper right", frameon=True, fontsize=8.5)
    ax1.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))

    # Right panel: actual vs target proportion
    bw = 0.34
    bars_a = ax2.bar(x - bw / 2, actual_pct, width=bw, color="#264653", label="Actual %")
    bars_t = ax2.bar(x + bw / 2, target_pct, width=bw, color="#CBD5E1", edgecolor="#64748B", label="Target 80:10:10 %")
    for b in bars_a:
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.4, f"{b.get_height():.2f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    for b in bars_t:
        ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.4, f"{b.get_height():.1f}%", ha="center", va="bottom", fontsize=8.2, color="#475569")

    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)
    ax2.set_ylabel("Share of Total Dataset (%)")
    ax2.set_ylim(0, 96)
    ax2.set_title("Actual vs. Target 80:10:10 Split Ratio")
    ax2.legend(loc="upper right", frameon=True, fontsize=8.5)

    fig.suptitle(
        f"EMOTIS Dataset Split Audit — {audit['split_proportions']['total_raw_rows']:,} Total Raw Rows (Exact 80:10:10 Split)",
        fontsize=13.5, fontweight="bold", y=1.03,
    )
    sns.despine(fig=fig)
    fig.savefig(out_path)
    plt.close(fig)


def plot_02_class_distribution(audit: dict[str, Any], out_path: Path) -> None:
    """Plot class counts (training) and cross-split class proportions for stratification."""
    imb = audit["class_imbalance"]["per_split"]
    chi = audit["class_imbalance"]["stratification_chi2_test"]
    lbl_by_emo = {v: str(k) for k, v in CANDIDATE_LABEL_MAP.items()}

    # Sort emotions by training count descending
    ordered_emos = sorted(EMOTION_ORDER, key=lambda e: imb["train"]["counts"][lbl_by_emo[e]]["count"], reverse=True)
    tr_counts = [imb["train"]["counts"][lbl_by_emo[e]]["count"] for e in ordered_emos]
    tr_pcts = [imb["train"]["counts"][lbl_by_emo[e]]["pct"] for e in ordered_emos]
    va_pcts = [imb["validation"]["counts"][lbl_by_emo[e]]["pct"] for e in ordered_emos]
    te_pcts = [imb["test"]["counts"][lbl_by_emo[e]]["pct"] for e in ordered_emos]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.2), gridspec_kw={"width_ratios": [1.05, 1.15]})

    y = np.arange(len(ordered_emos))
    colors = [EMOTION_COLORS[e] for e in ordered_emos]
    ax1.barh(y, tr_counts, color=colors, height=0.62)
    ax1.invert_yaxis()
    for i, (c, p) in enumerate(zip(tr_counts, tr_pcts)):
        ax1.text(c + 90, i, f"{c:,}  ({p:.1f}%)", va="center", ha="left", fontsize=9, fontweight="bold")
    ax1.set_yticks(y)
    ax1.set_yticklabels([f"{e.title()} (id={lbl_by_emo[e]})" for e in ordered_emos])
    ax1.set_xlabel("Training Row Count")
    ax1.set_xlim(0, max(tr_counts) * 1.28)
    ax1.set_title("Training Class Distribution (training.csv)")
    ax1.xaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))

    ratio = imb["train"]["imbalance_ratio_max_to_min"]
    entropy = imb["train"]["normalized_shannon_entropy"]
    ax1.text(
        0.97, 0.08,
        f"Max/Min Ratio: {ratio:.2f}×\nNorm. Entropy: {entropy:.3f}\nGini: {imb['train']['gini_coefficient']:.3f}",
        transform=ax1.transAxes, ha="right", va="bottom", fontsize=8.8,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "#FFFBEB", "edgecolor": "#D97706", "alpha": 0.95},
    )

    h = 0.25
    ax2.barh(y - h, tr_pcts, height=h, color=SPLIT_COLORS["train"], label="Train (n=16,000)")
    ax2.barh(y, va_pcts, height=h, color=SPLIT_COLORS["validation"], label="Validation (n=2,000)")
    ax2.barh(y + h, te_pcts, height=h, color=SPLIT_COLORS["test"], label="Test (n=2,000)")
    ax2.invert_yaxis()
    ax2.set_yticks(y)
    ax2.set_yticklabels([e.title() for e in ordered_emos])
    ax2.set_xlabel("Share Within Split (%)")
    ax2.set_xlim(0, max(tr_pcts + va_pcts + te_pcts) * 1.18)
    ax2.set_title(f"Stratification Check Across Splits (χ² p = {chi['p_value']:.4f})")
    ax2.legend(loc="lower right", frameon=True, fontsize=8.5)
    for i, (tp, vp, tep) in enumerate(zip(tr_pcts, va_pcts, te_pcts)):
        ax2.text(max(tp, vp, tep) + 0.5, i, f"Δ≤{max(abs(tp-vp), abs(tp-tep)):.1f} pp", va="center", fontsize=7.6, color="#475569")

    fig.suptitle(
        "EMOTIS Emotion Class Imbalance & Cross-Split Consistency",
        fontsize=13.5, fontweight="bold", y=1.03,
    )
    sns.despine(fig=fig)
    fig.savefig(out_path)
    plt.close(fig)


def plot_03_quality_and_leakage(audit: dict[str, Any], out_path: Path) -> None:
    """Plot within-split quality issues and cross-split text overlap matrix."""
    splits = ["train", "validation", "test"]
    metrics = [
        ("Exact (text, label)\nExtra Dups", [audit["duplicates_within_split"][s]["exact_row_duplicate_extra_rows"] for s in splits]),
        ("Exact text\nExtra Dups", [audit["duplicates_within_split"][s]["exact_text_duplicate_extra_rows"] for s in splits]),
        ("Exact Conflict\nUnique Texts", [audit["duplicates_within_split"][s]["exact_conflicting_unique_texts"] for s in splits]),
        ("Missing /\nEmpty Cells", [
            audit["missing_and_empty"][s]["empty_strings"]["text"]
            + audit["missing_and_empty"][s]["empty_strings"]["label"]
            + audit["missing_and_empty"][s]["pandas_default_nulls"].get("text", 0)
            + audit["missing_and_empty"][s]["pandas_default_nulls"].get("label", 0)
            for s in splits
        ]),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 5.0), gridspec_kw={"width_ratios": [1.2, 1.0]})

    x = np.arange(len(metrics))
    bw = 0.25
    for idx, sp_name in enumerate(splits):
        vals = [m[1][idx] for m in metrics]
        bars = ax1.bar(x + (idx - 1) * bw, vals, width=bw, color=SPLIT_COLORS[sp_name], label=sp_name.title())
        for b in bars:
            v = int(b.get_height())
            ax1.text(b.get_x() + b.get_width() / 2, v + 0.6, str(v), ha="center", va="bottom", fontsize=8.3, fontweight="bold")

    ax1.set_xticks(x)
    ax1.set_xticklabels([m[0] for m in metrics], fontsize=9)
    ax1.set_ylabel("Count")
    ax1.set_ylim(0, max(v for m in metrics for v in m[1]) * 1.25 + 3)
    ax1.set_title("Within-Split Data Quality Findings")
    ax1.legend(loc="upper right", frameon=True, fontsize=8.5)

    # Heatmap of exact text unique overlap (normalized in annotation)
    ov = audit["cross_split_overlap"]["pairwise"]
    mat = np.zeros((3, 3), dtype=int)
    totals = [audit["duplicates_within_split"][s]["unique_exact_texts"] for s in splits]
    for i in range(3):
        mat[i, i] = totals[i]
    mat[0, 1] = mat[1, 0] = ov["train_vs_validation"]["exact_text_unique_overlap"]
    mat[0, 2] = mat[2, 0] = ov["train_vs_test"]["exact_text_unique_overlap"]
    mat[1, 2] = mat[2, 1] = ov["validation_vs_test"]["exact_text_unique_overlap"]

    # Color off-diagonals separately via log scale mask
    mask_diag = np.eye(3, dtype=bool)
    annot = np.empty((3, 3), dtype=object)
    for i in range(3):
        for j in range(3):
            if i == j:
                annot[i, j] = f"{mat[i, j]:,}\n(unique)"
            else:
                pair_key = f"{splits[min(i,j)]}_vs_{splits[max(i,j)]}"
                norm_cnt = ov[pair_key]["normalized_text_unique_overlap"]
                conf_cnt = ov[pair_key]["conflicting_label_unique_texts_across_pair"]
                annot[i, j] = f"Exact: {mat[i, j]}\nNorm: {norm_cnt}\nConflicts: {conf_cnt}"

    sns.heatmap(
        mat, mask=mask_diag, annot=annot, fmt="", cmap="YlOrRd",
        xticklabels=[s.title() for s in splits], yticklabels=[s.title() for s in splits],
        linewidths=1.2, linecolor="white", cbar_kws={"label": "Exact Unique Overlapping Texts"},
        ax=ax2, annot_kws={"fontsize": 8.8, "fontweight": "bold"},
    )
    # Paint diagonal neutral gray with counts
    for i in range(3):
        ax2.add_patch(plt.Rectangle((i, i), 1, 1, fill=True, color="#E2E8F0", ec="white", lw=1.2))
        ax2.text(i + 0.5, i + 0.5, annot[i, i], ha="center", va="center", fontsize=8.8, color="#334155", fontweight="bold")
    ax2.set_title("Cross-Split Text Overlap (Leakage Audit)")

    fig.suptitle(
        "EMOTIS Data Quality, Duplicates & Cross-Split Leakage Audit (Raw Files Unmodified)",
        fontsize=13.5, fontweight="bold", y=1.03,
    )
    sns.despine(fig=fig, left=False, bottom=False)
    fig.savefig(out_path)
    plt.close(fig)


def plot_04_text_lengths(train_df: pd.DataFrame, out_path: Path) -> None:
    """Plot word & character count distributions strictly from training.csv."""
    fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.6))

    # Top-left: word count histogram
    ax = axes[0, 0]
    wc = train_df["word_count"]
    p50, p95, p99 = wc.quantile(0.5), wc.quantile(0.95), wc.quantile(0.99)
    sns.histplot(wc, discrete=True, kde=True, color="#264653", alpha=0.72, ax=ax)
    for val, lbl, col in [(p50, f"Median={p50:.0f}", "#2A9D8F"), (p95, f"p95={p95:.0f}", "#E9C46A"), (p99, f"p99={p99:.0f}", "#D55E00")]:
        ax.axvline(val, color=col, linestyle="--", linewidth=1.8, label=lbl)
    ax.set_title("Word Count Distribution (training.csv)")
    ax.set_xlabel("Words per Message")
    ax.set_ylabel("Message Count")
    ax.legend(frameon=True, fontsize=8.5)

    # Top-right: character count histogram
    ax = axes[0, 1]
    cc = train_df["char_count"]
    cp50, cp95, cp99 = cc.quantile(0.5), cc.quantile(0.95), cc.quantile(0.99)
    sns.histplot(cc, bins=45, kde=True, color="#3B82B6", alpha=0.72, ax=ax)
    for val, lbl, col in [(cp50, f"Median={cp50:.0f}", "#2A9D8F"), (cp95, f"p95={cp95:.0f}", "#E9C46A"), (cp99, f"p99={cp99:.0f}", "#D55E00")]:
        ax.axvline(val, color=col, linestyle="--", linewidth=1.8, label=lbl)
    ax.set_title("Character Count Distribution (training.csv)")
    ax.set_xlabel("Characters per Message")
    ax.set_ylabel("Message Count")
    ax.legend(frameon=True, fontsize=8.5)

    # Bottom-left: word count boxplot by emotion
    ax = axes[1, 0]
    sns.boxplot(
        data=train_df, x="emotion", y="word_count", order=EMOTION_ORDER,
        hue="emotion", hue_order=EMOTION_ORDER, palette=EMOTION_COLORS,
        dodge=False, legend=False, showfliers=True,
        flierprops={"marker": ".", "markersize": 2.8, "alpha": 0.35}, ax=ax,
    )
    ax.set_title("Word Count by Emotion Class (training.csv)")
    ax.set_xlabel("Emotion")
    ax.set_ylabel("Words per Message")
    ax.set_xticks(range(len(EMOTION_ORDER)))
    ax.set_xticklabels([e.title() for e in EMOTION_ORDER])

    # Bottom-right: cumulative coverage curve for transformer/LSTM max_len planning
    ax = axes[1, 1]
    sorted_wc = np.sort(wc.to_numpy())
    cdf = np.arange(1, len(sorted_wc) + 1) / len(sorted_wc) * 100.0
    ax.plot(sorted_wc, cdf, color="#264653", linewidth=2.2)
    for maxlen, xytext in ((32, (36, 62)), (48, (48, 79)), (64, (61, 88))):
        cov = float((wc <= maxlen).mean() * 100.0)
        ax.axvline(maxlen, color="#94A3B8", linestyle=":", linewidth=1.3)
        ax.scatter([maxlen], [cov], color="#D55E00", zorder=5, s=42)
        ax.annotate(f"len≤{maxlen}: {cov:.1f}%", xy=(maxlen, cov), xytext=xytext,
                    ha="center", fontsize=8.3, fontweight="bold", color="#334155",
                    bbox={"boxstyle": "round,pad=0.22", "facecolor": "white", "edgecolor": "#CBD5E1", "alpha": 0.92},
                    arrowprops={"arrowstyle": "-", "color": "#94A3B8", "lw": 0.9})
    ax.set_title("Sequence Coverage CDF (training.csv)")
    ax.set_xlabel("Max Word Count Threshold")
    ax.set_ylabel("Messages Fully Covered (%)")
    ax.set_xlim(0, 74)
    ax.set_ylim(0, 105)

    fig.suptitle(
        "EMOTIS Message Length Diagnostics — Strictly Training Split (Zero Test Leakage)",
        fontsize=13.5, fontweight="bold", y=1.01,
    )
    sns.despine(fig=fig)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def plot_05_distinctive_terms(audit: dict[str, Any], out_path: Path) -> None:
    """Plot top 10 TF-IDF lift distinctive terms per emotion (training.csv ONLY)."""
    ev = audit["label_mapping_verification"]["empirical_evidence_by_class"]
    fig, axes = plt.subplots(2, 3, figsize=(14.5, 8.2))
    axes_flat = axes.ravel()

    for idx, lbl in enumerate(range(6)):
        ax = axes_flat[idx]
        info = ev[str(lbl)]
        emo = info["mapped_emotion"]
        items = info["top_distinctive_terms_train_only"][:10][::-1]
        terms = [it["term"] for it in items]
        scores = [it["tfidf_lift"] for it in items]
        ax.barh(terms, scores, color=EMOTION_COLORS[emo], alpha=0.9)
        ax.set_title(f"{emo.title()} (label={lbl}, n={info['train_count']:,})", color="#1E293B")
        ax.set_xlabel("Mean TF-IDF Lift (In vs. Rest)")
        ax.xaxis.set_major_locator(mtick.MaxNLocator(nbins=4))
        ax.tick_params(axis="y", labelsize=9.2)
        ax.grid(axis="x", linestyle="--", alpha=0.5)
        ax.grid(axis="y", visible=False)

    fig.suptitle(
        "Empirical Label Verification: Top 10 Distinctive Terms per Emotion (training.csv Only)",
        fontsize=14, fontweight="bold", y=1.02,
    )
    sns.despine(fig=fig)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def plot_06_unigrams_bigrams_zipf(lex: dict[str, Any], out_path: Path) -> None:
    """Plot top unigrams, top bigrams, and Zipf rank-frequency curve (training.csv ONLY)."""
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15.8, 5.8), gridspec_kw={"width_ratios": [1.0, 1.1, 0.95]})

    unis = lex["top_unigrams_no_stopwords"][:18][::-1]
    ax1.barh([u["term"] for u in unis], [u["count"] for u in unis], color="#264653")
    ax1.set_title("Top 18 Unigrams\n(Stopwords Removed)")
    ax1.set_xlabel("Frequency")
    ax1.xaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))

    bis = lex["top_bigrams_no_stopwords"][:18][::-1]
    ax2.barh([b["term"] for b in bis], [b["count"] for b in bis], color="#2A9D8F")
    ax2.set_title("Top 18 Bigrams\n(Stopwords Removed)")
    ax2.set_xlabel("Frequency")

    freqs = np.asarray(lex["all_token_frequencies_sorted"], dtype=float)
    ranks = np.arange(1, len(freqs) + 1)
    ax3.loglog(ranks, freqs, color="#D55E00", linewidth=2.0)
    ax3.fill_between(ranks, freqs, 1, color="#D55E00", alpha=0.12)
    ax3.set_title("Vocabulary Zipf Curve\n(Raw Tokens, Log-Log)")
    ax3.set_xlabel("Token Rank (log)")
    ax3.set_ylabel("Token Frequency (log)")
    ax3.text(
        0.96, 0.94,
        f"Vocab: {lex['unique_vocab_size']:,}\nTokens: {lex['total_tokens']:,}\nHapax: {lex['hapax_legomena_count']:,} ({lex['hapax_legomena_pct_of_vocab']:.1f}%)",
        transform=ax3.transAxes, ha="right", va="top", fontsize=8.4,
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "edgecolor": "#CBD5E1"},
    )

    fig.suptitle(
        "EMOTIS Lexical Profile — Training Split Only (No Test Data Used)",
        fontsize=13.5, fontweight="bold", y=1.03,
    )
    sns.despine(fig=fig)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def plot_07_text_artifacts(lex: dict[str, Any], out_path: Path) -> None:
    """Plot prevalence of text preprocessing artifacts in training.csv."""
    art = lex["text_artifacts_and_patterns"]
    labels_map = {
        "contains_feel_or_feeling": "Contains 'feel' / 'feeling'",
        "contains_merged_contractions_e_g_im": "Merged contractions (im, dont, didnt)",
        "contains_split_contractions_e_g_i_m": "Split contractions (i m, don t)",
        "contains_repeated_chars_3plus": "Repeated chars (3+, e.g. 'sooo')",
        "contains_uppercase": "Contains uppercase letters",
        "contains_digits": "Contains digits (0–9)",
        "contains_punctuation": "Contains punctuation",
        "contains_apostrophe": "Contains apostrophe (')",
        "contains_urls": "Contains literal URLs (http://)",
        "contains_html_or_entities": "Contains literal HTML (<tag>/&ent;)",
        "contains_stripped_url_html_tokens": "Stripped URL/HTML tokens (href/http/www)",
        "contains_stripped_html_entities": "Stripped HTML entities (amp/nbsp/quot)",
        "contains_non_ascii": "Contains non-ASCII / emojis",
    }
    rows = sorted(
        [(labels_map[k], v["pct"], v["count"]) for k, v in art.items()],
        key=lambda r: r[1],
    )
    names = [r[0] for r in rows]
    pcts = [r[1] for r in rows]
    cnts = [r[2] for r in rows]

    fig, ax = plt.subplots(figsize=(10.6, 5.4))
    bar_colors = ["#2A9D8F" if p >= 10 else "#64748B" if p > 0 else "#CBD5E1" for p in pcts]
    ax.barh(names, pcts, color=bar_colors, height=0.66)
    for i, (p, c) in enumerate(zip(pcts, cnts)):
        ax.text(p + 0.8, i, f"{p:.2f}%  ({c:,})", va="center", ha="left", fontsize=8.7, fontweight="bold")

    ax.set_xlabel("Share of Training Messages (%)")
    ax.set_xlim(0, max(pcts) * 1.24 + 5)
    ax.set_title("Text Preprocessing State & Noise Artifact Prevalence (training.csv Only)", fontsize=12.8, fontweight="bold")
    sns.despine(fig=fig)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def plot_08_conflict_heatmap(combined_df: pd.DataFrame, out_path: Path) -> None:
    """Plot symmetric emotion-pair co-occurrence matrix among conflicting texts."""
    grp = combined_df.groupby("__norm_text")["label"].apply(lambda s: sorted({int(x) for x in s}))
    conflicts = grp[grp.map(len) > 1]

    mat = np.zeros((6, 6), dtype=int)
    for lbls in conflicts:
        for i in range(len(lbls)):
            for j in range(i + 1, len(lbls)):
                a, b = lbls[i], lbls[j]
                mat[a, b] += 1
                mat[b, a] += 1

    names = [CANDIDATE_LABEL_MAP[i].title() for i in range(6)]
    fig, ax = plt.subplots(figsize=(7.6, 6.2))
    mask = np.eye(6, dtype=bool)
    sns.heatmap(
        mat, mask=mask, annot=True, fmt="d", cmap="PuRd",
        xticklabels=names, yticklabels=names, linewidths=1.0, linecolor="white",
        cbar_kws={"label": "Conflicting Unique Texts (Exact Normalized Match)"},
        ax=ax, annot_kws={"fontsize": 10.5, "fontweight": "bold"},
    )
    for i in range(6):
        ax.add_patch(plt.Rectangle((i, i), 1, 1, fill=True, color="#F1F5F9", ec="white", lw=1.0))
        ax.text(i + 0.5, i + 0.5, "—", ha="center", va="center", color="#94A3B8", fontsize=11)

    ax.set_title(
        f"Conflicting Emotion Label Pairs Across Combined Corpus\n(n = {len(conflicts)} unique normalized conflicting texts — audit only)",
        fontsize=11.8, fontweight="bold", pad=12,
    )
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def write_eda_markdown(summary: dict[str, Any], out_path: Path) -> None:
    """Render concise, actionable EDA Markdown report grounded strictly in real stats."""
    tr_len = summary["length_stats"]["train"]
    lex = summary["lexical_analysis_train_only"]
    art = lex["text_artifacts_and_patterns"]

    lines = [
        "# EMOTIS — Phase 2: Exploratory Data Analysis (EDA) Report",
        "",
        f"> Generated: `{summary['generated_at_utc']}`  ",
        "> Leakage policy: **Structural/audit checks** inspect all 3 splits; **all linguistic, vocabulary, n-gram, length-planning, and noise diagnostics** are computed strictly on `training.csv`.",
        "",
        "## 1. Key Structural Highlights (from Phase 1 Audit)",
        "",
        f"- **Dataset size**: `{summary['audit_highlights']['total_raw_rows']:,}` rows (`{summary['audit_highlights']['ratio_string']}` split ratio).",
        f"- **Missing / empty / malformed values**: `{summary['audit_highlights']['total_missing_or_empty']}` across all 3 CSV files.",
        f"- **Combined duplicate rows**: `{summary['audit_highlights']['combined_exact_row_extra_dups']}` exact `(text, label)` extra rows; `{summary['audit_highlights']['combined_exact_text_extra_dups']}` exact `text` extra rows.",
        f"- **Conflicting labels**: `{summary['audit_highlights']['combined_exact_conflict_texts']}` unique exact texts carry >1 emotion label across the combined corpus.",
        f"- **Cross-split overlap (leakage)**: `train∩val={summary['audit_highlights']['train_val_exact_overlap']}`, `train∩test={summary['audit_highlights']['train_test_exact_overlap']}`, `val∩test={summary['audit_highlights']['val_test_exact_overlap']}` exact unique texts.",
        f"- **Class imbalance**: `{summary['audit_highlights']['imbalance_ratio_train']:.2f}×` (`joy` vs `surprise`) — **{summary['audit_highlights']['severity']}**.",
        "",
        "## 2. Message Length Distribution (`training.csv` Only)",
        "",
        "| Metric | Min | p05 | p25 | Median | Mean | Std | p75 | p90 | p95 | p99 | Max |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| Words | {tr_len['word_count']['min']} | {tr_len['word_count']['p05']:.0f} | {tr_len['word_count']['p25']:.0f} | "
        f"{tr_len['word_count']['median']:.0f} | {tr_len['word_count']['mean']:.2f} | {tr_len['word_count']['std']:.2f} | "
        f"{tr_len['word_count']['p75']:.0f} | {tr_len['word_count']['p90']:.0f} | {tr_len['word_count']['p95']:.0f} | "
        f"{tr_len['word_count']['p99']:.0f} | {tr_len['word_count']['max']} |",
        f"| Chars | {tr_len['char_count']['min']} | {tr_len['char_count']['p05']:.0f} | {tr_len['char_count']['p25']:.0f} | "
        f"{tr_len['char_count']['median']:.0f} | {tr_len['char_count']['mean']:.2f} | {tr_len['char_count']['std']:.2f} | "
        f"{tr_len['char_count']['p75']:.0f} | {tr_len['char_count']['p90']:.0f} | {tr_len['char_count']['p95']:.0f} | "
        f"{tr_len['char_count']['p99']:.0f} | {tr_len['char_count']['max']} |",
        "",
        f"- Very short messages (`≤ 3` words): **{tr_len['very_short_le_3_words']}**",
        f"- Very long messages (`≥ 50` words): **{tr_len['very_long_ge_50_words']}**",
        f"- Recommended neural `max_len`: **64–96 tokens** covers virtually all messages (raw word max = `{tr_len['word_count']['max']}`; p99 = `{tr_len['word_count']['p99']:.0f}` words).",
        "",
        "### Per-Emotion Length Profile (`training.csv` Only)",
        "",
        "| Emotion | Count | Median Words | Mean Words | p95 Words | Max Words | Mean Chars |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for emo in EMOTION_ORDER:
        e = tr_len["by_emotion"][emo]
        lines.append(
            f"| `{emo}` | {e['count']:,} | {e['word_count_median']:.0f} | {e['word_count_mean']:.2f} | "
            f"{e['word_count_p95']:.0f} | {e['word_count_max']} | {e['char_count_mean']:.1f} |"
        )

    lines += [
        "",
        "## 3. Lexical & Vocabulary Profile (`training.csv` Only)",
        "",
        f"- **Total whitespace tokens**: `{lex['total_tokens']:,}`",
        f"- **Unique vocabulary size**: `{lex['unique_vocab_size']:,}` (Type-Token Ratio: `{lex['type_token_ratio']:.4f}`)",
        f"- **Hapax legomena (freq = 1)**: `{lex['hapax_legomena_count']:,}` (`{lex['hapax_legomena_pct_of_vocab']:.2f}%` of vocabulary)",
        f"- **Tokens appearing ≥ 2 times**: `{lex['tokens_freq_ge_2']:,}` | **≥ 5 times**: `{lex['tokens_freq_ge_5']:,}`",
        "",
        "**Top 15 Unigrams (English stopwords removed)**: "
        + ", ".join(f"`{u['term']}` ({u['count']:,})" for u in lex["top_unigrams_no_stopwords"][:15]),
        "",
        "**Top 12 Bigrams (English stopwords removed)**: "
        + ", ".join(f"`{b['term']}` ({b['count']:,})" for b in lex["top_bigrams_no_stopwords"][:12]),
        "",
        "## 4. Text Preprocessing State & Artifacts (`training.csv` Only)",
        "",
        "| Pattern / Artifact | Count | % of Training Rows |",
        "| --- | ---: | ---: |",
    ]
    for key, val in art.items():
        lines.append(f"| `{key}` | {val['count']:,} | {val['pct']:.2f}% |")

    lines += [
        "",
        "## 5. Generated Visualizations (`reports/figures/`)",
        "",
        "| File | Scope | Description |",
        "| --- | --- | --- |",
    ]
    for fig_info in summary["figures"]:
        lines.append(f"| `{fig_info['file_name']}` | {fig_info['scope']} | {fig_info['description']} |")

    lines += [
        "",
        "## 6. Engineering Recommendations Before Model Training (No Actions Taken Yet)",
        "",
        "1. **Leakage remediation strategy (decide before training)**: Review `reports/cross_split_overlap.csv` and `reports/conflicting_labels.csv`. Because raw files are preserved untouched, build a separate versioned processed split inside `ml/data/processed/` ONLY after your sign-off — and keep `test.csv` untouched (report both raw-test and deduplicated-test metrics if evaluating leakage impact).",
        f"2. **Corpus normalization & stripped-HTML artifacts**: This dataset is already lowercased and punctuation-stripped, with both **merged** (`im`, `didnt`) and **split** (`i m`, `don t`) contractions, stripped HTML/URL fragments (`href`, `http`, `www`, `nofollow` in `{art['contains_stripped_url_html_tokens']['count']}` rows; `amp`/`nbsp`/`quot` in `{art['contains_stripped_html_entities']['count']}` rows), and `{art['contains_feel_or_feeling']['pct']:.2f}%` of rows containing `'feel'/'feeling'`. For SMS production inference, ensure preprocessing handles apostrophes, casing, emojis, HTML/URL stripping, and non-`'feel'` everyday SMS phrasing (domain-shift risk!).",
        "3. **Imbalance-aware modeling & evaluation**: With a ~`9.37×` imbalance ratio (`joy` vs `surprise`), optimize and select models using **Macro-F1** (not accuracy alone), track per-class Precision/Recall/F1 (especially `surprise` and `love`), and test `class_weight='balanced'` during baseline linear modeling.",
        "4. **Do NOT silently drop duplicates or conflicts**: Document every deduplication or conflict-resolution rule explicitly as a reproducible preprocessing step in `ml/data/processed/`.",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def run_eda() -> dict[str, Any]:
    """Run Phase 1 audit (read-only) + Phase 2 EDA and write all reports and charts."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    configure_style()

    audit = run_audit()
    splits = load_raw_splits()
    for df in splits.values():
        df["emotion"] = df["label"].astype(int).map(CANDIDATE_LABEL_MAP)
        df["char_count"] = df["text"].str.len()
        df["word_count"] = df["text"].str.split().str.len()
    combined = pd.concat(list(splits.values()), ignore_index=True)

    length_stats = {
        split_name: compute_length_stats(df)
        for split_name, df in splits.items()
    }
    lexical = compute_training_lexical_analysis(splits["train"])

    figure_specs = [
        ("01_split_proportions_and_counts.png", "All splits (audit)", "Row counts, uniqueness, and actual vs. 80:10:10 split ratio", lambda p: plot_01_split_proportions(audit, p)),
        ("02_class_distribution_and_imbalance.png", "All splits (audit)", "Class distribution, imbalance metrics, and chi-square stratification check", lambda p: plot_02_class_distribution(audit, p)),
        ("03_data_quality_and_leakage.png", "All splits (audit)", "Missing/duplicate/conflict counts and cross-split overlap matrix", lambda p: plot_03_quality_and_leakage(audit, p)),
        ("04_text_length_distributions.png", "Training only", "Word/character histograms, per-class boxplots, and sequence coverage CDF", lambda p: plot_04_text_lengths(splits["train"], p)),
        ("05_top_distinctive_terms_per_emotion.png", "Training only", "Top 10 TF-IDF lift terms per emotion confirming label mapping", lambda p: plot_05_distinctive_terms(audit, p)),
        ("06_top_unigrams_bigrams_training.png", "Training only", "Top unigrams, bigrams, and Zipf vocabulary rank-frequency curve", lambda p: plot_06_unigrams_bigrams_zipf(lexical, p)),
        ("07_text_artifacts_and_noise_training.png", "Training only", "Prevalence of contractions, digits, URLs, emojis, and 'feel' anchor tokens", lambda p: plot_07_text_artifacts(lexical, p)),
        ("08_cross_split_label_conflict_examples.png", "Combined (audit)", "Co-occurrence heatmap of conflicting emotion label pairs", lambda p: plot_08_conflict_heatmap(combined, p)),
    ]

    figures_meta: list[dict[str, Any]] = []
    for fname, scope, desc, fn in figure_specs:
        fpath = FIGURES_DIR / fname
        fn(fpath)
        figures_meta.append({
            "file_name": fname,
            "relative_path": f"reports/figures/{fname}",
            "scope": scope,
            "description": desc,
            "size_bytes": int(fpath.stat().st_size),
        })

    # Remove full sorted frequency list before serializing JSON to keep file concise
    lexical_json = {k: v for k, v in lexical.items() if k != "all_token_frequencies_sorted"}

    total_missing_or_empty = sum(
        m["empty_strings"]["text"]
        + m["empty_strings"]["label"]
        + m["whitespace_only_strings"]["text"]
        + m["whitespace_only_strings"]["label"]
        + m["pandas_default_nulls"].get("text", 0)
        + m["pandas_default_nulls"].get("label", 0)
        for m in audit["missing_and_empty"].values()
    )

    summary: dict[str, Any] = {
        "project": "EMOTIS — SMS Emotion Analyzer",
        "phase": "Phase 2 — Exploratory Data Analysis",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_files_modified": False,
        "records_deleted": 0,
        "leakage_policy": "Linguistic/lexical/length-planning EDA computed on training.csv only; integrity audits inspect all splits.",
        "audit_highlights": {
            "total_raw_rows": audit["split_proportions"]["total_raw_rows"],
            "ratio_string": audit["split_proportions"]["ratio_string"],
            "total_missing_or_empty": total_missing_or_empty,
            "combined_exact_row_extra_dups": audit["duplicates_and_conflicts_combined"]["exact_row_duplicate_extra_rows"],
            "combined_exact_text_extra_dups": audit["duplicates_and_conflicts_combined"]["exact_text_duplicate_extra_rows"],
            "combined_exact_conflict_texts": audit["duplicates_and_conflicts_combined"]["exact_conflicting_unique_texts"],
            "train_val_exact_overlap": audit["cross_split_overlap"]["pairwise"]["train_vs_validation"]["exact_text_unique_overlap"],
            "train_test_exact_overlap": audit["cross_split_overlap"]["pairwise"]["train_vs_test"]["exact_text_unique_overlap"],
            "val_test_exact_overlap": audit["cross_split_overlap"]["pairwise"]["validation_vs_test"]["exact_text_unique_overlap"],
            "imbalance_ratio_train": audit["class_imbalance"]["per_split"]["train"]["imbalance_ratio_max_to_min"],
            "severity": audit["class_imbalance"]["severity_assessment"],
        },
        "length_stats": length_stats,
        "lexical_analysis_train_only": lexical_json,
        "figures": figures_meta,
    }

    (REPORTS_DIR / "eda_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_eda_markdown(summary, REPORTS_DIR / "eda_report.md")
    return summary


if __name__ == "__main__":
    result = run_eda()
    tr = result["length_stats"]["train"]
    lx = result["lexical_analysis_train_only"]
    print(f"[EDA COMPLETE] Generated {len(result['figures'])} figures in {FIGURES_DIR}")
    print(
        f"  Train word length: min={tr['word_count']['min']}, median={tr['word_count']['median']:.0f}, "
        f"mean={tr['word_count']['mean']:.2f}, p95={tr['word_count']['p95']:.0f}, max={tr['word_count']['max']}"
    )
    print(
        f"  Train vocab: {lx['unique_vocab_size']:,} unique / {lx['total_tokens']:,} total tokens "
        f"(hapax={lx['hapax_legomena_pct_of_vocab']:.1f}%)"
    )
    print(f"  Summary saved to: {REPORTS_DIR / 'eda_report.md'}")
