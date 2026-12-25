"""Phase 2: leakage-safe TF-IDF + classical baselines for EMOTIS.

Protocol:
- Fit TfidfVectorizer on ``train_clean`` only.
- Score every (vectorizer × classifier) candidate on ``validation_clean``.
- Select the winner by validation Macro-F1, then validation balanced accuracy.
- Load and score ``test_clean`` only after selection is frozen (once).
- Never modify raw or processed CSV files.

The one-shot test evaluation has already been spent. This script refuses to run
unless ``--unlock-test-evaluation`` is passed, because a run re-scores the test
set and overwrites the Phase 2 models and reports.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC
from sklearn.utils.class_weight import compute_sample_weight

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.evaluation.data_access import TestSetLockedError  # noqa: E402
from ml.evaluation.metrics import (  # noqa: E402
    EMOTION_ORDER,
    LABEL_IDS,
    LABEL_MAP,
    compute_split_metrics,
    selection_key,
)

PROCESSED_DIR = REPO_ROOT / "ml" / "data" / "processed"
MODELS_DIR = REPO_ROOT / "models"
REPORTS_DIR = REPO_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

RANDOM_SEED = 42
# sklearn lowercases before tokenizing, so the cleaned sentinel `<URL>` is matched as `<url>`.
TOKEN_PATTERN = r"(?u)(?:<url>|\b\w+\b)"

EMOTION_COLORS = {
    "sadness": "#3B82B6",
    "joy": "#E69F00",
    "love": "#CC79A7",
    "anger": "#D55E00",
    "fear": "#6A5ACD",
    "surprise": "#009E73",
}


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


def load_xy(path: Path) -> tuple[list[str], np.ndarray]:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    if list(df.columns) != ["text", "label"]:
        raise ValueError(f"Unexpected schema in {path}: {list(df.columns)}")
    texts = df["text"].tolist()
    labels = df["label"].astype(int).to_numpy()
    return texts, labels


def vectorizer_grid() -> list[dict[str, Any]]:
    """Small grid around the approved default TF-IDF configuration."""
    configs: list[dict[str, Any]] = []
    for ngram, min_df, max_features, stop_words in product(
        ((1, 2), (1, 1)),
        (2, 3),
        (None, 20_000),
        (None, "english"),
    ):
        configs.append({
            "ngram_range": ngram,
            "min_df": min_df,
            "max_features": max_features,
            "stop_words": stop_words,
            "sublinear_tf": True,
            "lowercase": True,
            "token_pattern": TOKEN_PATTERN,
        })
    return configs


def is_default_vectorizer(cfg: dict[str, Any]) -> bool:
    return (
        tuple(cfg["ngram_range"]) == (1, 2)
        and cfg["min_df"] == 2
        and cfg["max_features"] is None
        and cfg["stop_words"] is None
        and cfg["sublinear_tf"] is True
    )


def make_vectorizer(cfg: dict[str, Any]) -> TfidfVectorizer:
    return TfidfVectorizer(
        ngram_range=tuple(cfg["ngram_range"]),
        min_df=cfg["min_df"],
        max_features=cfg["max_features"],
        stop_words=cfg["stop_words"],
        sublinear_tf=cfg["sublinear_tf"],
        lowercase=cfg["lowercase"],
        token_pattern=cfg["token_pattern"],
    )


def classifier_specs(seed: int) -> list[dict[str, Any]]:
    return [
        {
            "model_family": "logreg",
            "display_name": "Logistic Regression",
            "weighting": "class_weight=None",
            "builder": lambda: LogisticRegression(
                solver="lbfgs",
                max_iter=2000,
                class_weight=None,
                random_state=seed,
            ),
            "use_balanced_sample_weight": False,
        },
        {
            "model_family": "logreg",
            "display_name": "Logistic Regression",
            "weighting": "class_weight=balanced",
            "builder": lambda: LogisticRegression(
                solver="lbfgs",
                max_iter=2000,
                class_weight="balanced",
                random_state=seed,
            ),
            "use_balanced_sample_weight": False,
        },
        {
            "model_family": "linearsvm",
            "display_name": "Linear SVM",
            "weighting": "class_weight=None",
            "builder": lambda: LinearSVC(
                C=1.0,
                class_weight=None,
                max_iter=4000,
                dual="auto",
                random_state=seed,
            ),
            "use_balanced_sample_weight": False,
        },
        {
            "model_family": "linearsvm",
            "display_name": "Linear SVM",
            "weighting": "class_weight=balanced",
            "builder": lambda: LinearSVC(
                C=1.0,
                class_weight="balanced",
                max_iter=4000,
                dual="auto",
                random_state=seed,
            ),
            "use_balanced_sample_weight": False,
        },
        {
            "model_family": "mnb",
            "display_name": "Multinomial Naive Bayes",
            "weighting": "sample_weight=None",
            "builder": lambda: MultinomialNB(),
            "use_balanced_sample_weight": False,
        },
        {
            "model_family": "mnb",
            "display_name": "Multinomial Naive Bayes",
            "weighting": "sample_weight=balanced",
            "builder": lambda: MultinomialNB(),
            "use_balanced_sample_weight": True,
        },
    ]


def cfg_public(cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "ngram_range": list(cfg["ngram_range"]),
        "min_df": cfg["min_df"],
        "max_features": cfg["max_features"],
        "stop_words": cfg["stop_words"],
        "sublinear_tf": cfg["sublinear_tf"],
        "lowercase": cfg["lowercase"],
        "token_pattern": cfg["token_pattern"],
    }


def plot_val_macro_f1(rows: list[dict[str, Any]], out_path: Path) -> None:
    df = pd.DataFrame(rows)
    df["label"] = df["display_name"] + "\n" + df["weighting"]
    order = (
        df.sort_values(["val_macro_f1", "val_balanced_accuracy"], ascending=False)["run_id"]
        .head(12)
        .tolist()
    )
    plot_df = df[df["run_id"].isin(order)].copy()
    plot_df["run_id"] = pd.Categorical(plot_df["run_id"], categories=order, ordered=True)
    plot_df = plot_df.sort_values("run_id")

    fig, ax = plt.subplots(figsize=(13.2, 6.2))
    colors = ["#264653" if r else "#2A9D8F" for r in plot_df["is_selected"]]
    ax.bar(range(len(plot_df)), plot_df["val_macro_f1"], color=colors, width=0.72)
    ax.set_xticks(range(len(plot_df)))
    ax.set_xticklabels(
        [f"{n}\n{w}" for n, w in zip(plot_df["display_name"], plot_df["weighting"])],
        fontsize=8.0,
    )
    ax.set_ylabel("Validation Macro F1")
    ax.set_ylim(0, min(1.0, float(plot_df["val_macro_f1"].max()) + 0.12))
    ax.set_title("Top Validation Macro-F1 Candidates (dark bar = selected winner)")
    for i, v in enumerate(plot_df["val_macro_f1"]):
        ax.text(i, v + 0.012, f"{v:.3f}", ha="center", va="bottom", fontsize=8.2, fontweight="bold")
    sns.despine(fig=fig)
    fig.savefig(out_path)
    plt.close(fig)


def plot_per_class_f1(
    val_metrics: dict[str, Any],
    test_metrics: dict[str, Any],
    out_path: Path,
) -> None:
    x = np.arange(len(EMOTION_ORDER))
    val_f1 = [val_metrics["per_class"][e]["f1"] for e in EMOTION_ORDER]
    test_f1 = [test_metrics["per_class"][e]["f1"] for e in EMOTION_ORDER]
    fig, ax = plt.subplots(figsize=(12.4, 5.4))
    bw = 0.36
    ax.bar(x - bw / 2, val_f1, width=bw, color="#2A9D8F", label="Validation (selection split)")
    ax.bar(x + bw / 2, test_f1, width=bw, color="#E76F51", label="Test (one-shot, locked)")
    ax.set_xticks(x)
    ax.set_xticklabels([e.title() for e in EMOTION_ORDER])
    ax.set_ylabel("F1")
    ax.set_ylim(0, 1.08)
    ax.set_title("Selected Model — Per-Class F1 (Love & Surprise highlighted)")
    ax.legend(frameon=True, fontsize=8.6)
    for i, emo in enumerate(EMOTION_ORDER):
        if emo in {"love", "surprise"}:
            ax.get_xticklabels()[i].set_fontweight("bold")
            ax.get_xticklabels()[i].set_color(EMOTION_COLORS[emo])
        ax.text(i - bw / 2, val_f1[i] + 0.02, f"{val_f1[i]:.2f}", ha="center", fontsize=7.6)
        ax.text(i + bw / 2, test_f1[i] + 0.02, f"{test_f1[i]:.2f}", ha="center", fontsize=7.6)
    sns.despine(fig=fig)
    fig.savefig(out_path)
    plt.close(fig)


def plot_confusion_matrices(
    val_metrics: dict[str, Any],
    test_metrics: dict[str, Any],
    out_path: Path,
) -> None:
    labels = [e.title() for e in EMOTION_ORDER]
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 5.8))
    for ax, metrics, title in (
        (axes[0], val_metrics, "Validation confusion matrix"),
        (axes[1], test_metrics, "Test confusion matrix (one-shot)"),
    ):
        cm = np.asarray(metrics["confusion_matrix"], dtype=float)
        row_sum = cm.sum(axis=1, keepdims=True)
        row_sum[row_sum == 0] = 1.0
        cm_norm = cm / row_sum
        sns.heatmap(
            cm_norm,
            annot=cm.astype(int),
            fmt="d",
            cmap="YlGnBu",
            xticklabels=labels,
            yticklabels=labels,
            ax=ax,
            cbar=True,
            vmin=0,
            vmax=1,
        )
        ax.set_xlabel("Predicted")
        ax.set_ylabel("True")
        ax.set_title(f"{title}\nMacro-F1={metrics['macro_f1']:.4f}")
    fig.suptitle("Selected Baseline — Confusion Matrices (cell label = count, color = row recall)", fontsize=13.0, fontweight="bold", y=1.03)
    sns.despine(fig=fig, left=True, bottom=True)
    fig.savefig(out_path)
    plt.close(fig)


def write_markdown(report: dict[str, Any], out_path: Path) -> None:
    sel = report["selected"]
    val = sel["validation_metrics"]
    tes = sel["test_metrics"]
    lines = [
        "# EMOTIS — Phase 2: TF-IDF Baseline Training Report",
        "",
        f"> Generated: `{report['generated_at_utc']}`  ",
        f"> Random seed: `{report['random_seed']}`  ",
        f"> Test evaluations performed: **`{report['test_evaluation_count']}`** (1 = still one-shot)  ",
        f"> Test used for tuning: **`{report['test_used_for_tuning']}`**",
        "",
        "## 1. Protocol",
        "",
        "- Vectorizers were fitted on `ml/data/processed/train_clean.csv` only.",
        "- Every candidate was scored on `validation_clean.csv` using Macro-F1.",
        "- Tie-break: validation balanced accuracy.",
        "- `test_clean.csv` was loaded only after the winner was frozen, then scored once.",
        "- Raw and cleaned CSVs were not modified.",
        "",
        f"- Train rows: **{report['n_train']:,}**",
        f"- Validation rows: **{report['n_validation']:,}**",
        f"- Test rows: **{report['n_test']:,}**",
        f"- TF-IDF token pattern (preserves the `<URL>` sentinel as `<url>` after lowercase): `{TOKEN_PATTERN}`",
        f"- Candidates evaluated on validation: **{report['n_candidates']}**",
        "",
        "## 2. Selected Model",
        "",
        f"- **Family:** `{sel['display_name']}`",
        f"- **Weighting:** `{sel['weighting']}`",
        f"- **Vectorizer:** ngram={sel['vectorizer']['ngram_range']}, min_df={sel['vectorizer']['min_df']}, "
        f"max_features={sel['vectorizer']['max_features']}, stop_words={sel['vectorizer']['stop_words']}, "
        f"sublinear_tf={sel['vectorizer']['sublinear_tf']}",
        f"- **Vocab size:** `{sel['vocab_size']:,}`  |  `<url>` in vocab: `{sel['url_token_in_vocab']}`",
        f"- **Artifact:** `{sel['artifact_path']}`",
        "",
        "## 3. Validation vs One-Shot Test (Selected Model)",
        "",
        "| Split | Accuracy | Balanced Acc. | Macro F1 | Weighted F1 | Love F1 | Surprise F1 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        (
            f"| Validation | {val['accuracy']:.4f} | {val['balanced_accuracy']:.4f} | "
            f"**{val['macro_f1']:.4f}** | {val['weighted_f1']:.4f} | "
            f"{val['love']['f1']:.4f} | {val['surprise']['f1']:.4f} |"
        ),
        (
            f"| Test (locked) | {tes['accuracy']:.4f} | {tes['balanced_accuracy']:.4f} | "
            f"**{tes['macro_f1']:.4f}** | {tes['weighted_f1']:.4f} | "
            f"{tes['love']['f1']:.4f} | {tes['surprise']['f1']:.4f} |"
        ),
        "",
        "## 4. Per-Class Metrics — Selected Model",
        "",
        "### Validation",
        "",
        "| Emotion | Precision | Recall | F1 | Support |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for emo in EMOTION_ORDER:
        c = val["per_class"][emo]
        lines.append(f"| `{emo}` | {c['precision']:.4f} | {c['recall']:.4f} | {c['f1']:.4f} | {c['support']} |")
    lines += [
        "",
        "### Test (one-shot)",
        "",
        "| Emotion | Precision | Recall | F1 | Support |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for emo in EMOTION_ORDER:
        c = tes["per_class"][emo]
        lines.append(f"| `{emo}` | {c['precision']:.4f} | {c['recall']:.4f} | {c['f1']:.4f} | {c['support']} |")

    lines += [
        "",
        "## 5. Best Candidate Per Model Family (Validation)",
        "",
        "| Family | Weighting | ngram | min_df | stop_words | max_features | Val Macro F1 | Val Bal. Acc. | Love F1 | Surprise F1 |",
        "| --- | --- | --- | ---: | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in report["best_per_family"]:
        v = row["vectorizer"]
        lines.append(
            f"| `{row['display_name']}` | `{row['weighting']}` | {v['ngram_range']} | {v['min_df']} | "
            f"`{v['stop_words']}` | {v['max_features']} | **{row['val_macro_f1']:.4f}** | "
            f"{row['val_balanced_accuracy']:.4f} | {row['val_love_f1']:.4f} | {row['val_surprise_f1']:.4f} |"
        )

    lines += [
        "",
        "## 6. Default Vectorizer Sweep `(1,2)` / `min_df=2` / `stop_words=None`",
        "",
        "| Model | Weighting | Val Macro F1 | Val Bal. Acc. | Love F1 | Surprise F1 |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in report["default_vectorizer_results"]:
        lines.append(
            f"| `{row['display_name']}` | `{row['weighting']}` | {row['val_macro_f1']:.4f} | "
            f"{row['val_balanced_accuracy']:.4f} | {row['val_love_f1']:.4f} | {row['val_surprise_f1']:.4f} |"
        )

    lines += [
        "",
        "## 7. Top 15 Validation Candidates",
        "",
        "| Rank | Model | Weighting | ngram | min_df | stop_words | Val Macro F1 | Val Bal. Acc. |",
        "| ---: | --- | --- | --- | ---: | --- | ---: | ---: |",
    ]
    for i, row in enumerate(report["top_candidates"], start=1):
        v = row["vectorizer"]
        mark = " **← selected**" if row["is_selected"] else ""
        lines.append(
            f"| {i} | `{row['display_name']}`{mark} | `{row['weighting']}` | {v['ngram_range']} | "
            f"{v['min_df']} | `{v['stop_words']}` | {row['val_macro_f1']:.4f} | {row['val_balanced_accuracy']:.4f} |"
        )

    lines += [
        "",
        "## 8. Artifacts",
        "",
    ]
    for k, v in report["outputs"].items():
        lines.append(f"- `{k}`: `{v}`")
    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def previous_test_evaluations() -> int:
    """Test evaluations already recorded by the last run (0 if none)."""
    path = REPORTS_DIR / "baseline_report.json"
    if not path.exists():
        return 0
    return int(json.loads(path.read_text(encoding="utf-8")).get("test_evaluation_count", 0))


def run_training(allow_test_evaluation: bool = False) -> dict[str, Any]:
    if not allow_test_evaluation:
        raise TestSetLockedError(
            "The test set is locked: Phase 2 already used its one-shot evaluation. Running this script "
            "would score it again and overwrite the baseline models and reports. "
            "Pass --unlock-test-evaluation only if that is intended."
        )
    prior_test_evaluations = previous_test_evaluations()
    np.random.seed(RANDOM_SEED)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    train_texts, y_train = load_xy(PROCESSED_DIR / "train_clean.csv")
    val_texts, y_val = load_xy(PROCESSED_DIR / "validation_clean.csv")
    if sorted(set(y_train.tolist())) != LABEL_IDS or sorted(set(y_val.tolist())) != LABEL_IDS:
        raise RuntimeError("Expected labels 0-5 in train and validation.")

    test_loaded = False
    test_evaluation_count = 0

    rows: list[dict[str, Any]] = []
    best_key = (-1.0, -1.0)
    best_pack: dict[str, Any] | None = None
    run_id = 0

    for vec_cfg in vectorizer_grid():
        vectorizer = make_vectorizer(vec_cfg)
        x_train = vectorizer.fit_transform(train_texts)
        x_val = vectorizer.transform(val_texts)
        vocab_size = int(len(vectorizer.vocabulary_))
        url_in_vocab = "<url>" in vectorizer.vocabulary_
        if test_loaded:
            raise RuntimeError("Test set was loaded before model selection finished.")

        for spec in classifier_specs(RANDOM_SEED):
            clf = spec["builder"]()
            fit_kwargs: dict[str, Any] = {}
            if spec["use_balanced_sample_weight"]:
                fit_kwargs["sample_weight"] = compute_sample_weight("balanced", y_train)
            clf.fit(x_train, y_train, **fit_kwargs)
            val_pred = clf.predict(x_val)
            val_metrics = compute_split_metrics(y_val, val_pred)
            run_id += 1
            row = {
                "run_id": run_id,
                "model_family": spec["model_family"],
                "display_name": spec["display_name"],
                "weighting": spec["weighting"],
                "vectorizer": cfg_public(vec_cfg),
                "is_default_vectorizer": is_default_vectorizer(vec_cfg),
                "vocab_size": vocab_size,
                "url_token_in_vocab": url_in_vocab,
                "val_macro_f1": val_metrics["macro_f1"],
                "val_balanced_accuracy": val_metrics["balanced_accuracy"],
                "val_accuracy": val_metrics["accuracy"],
                "val_weighted_f1": val_metrics["weighted_f1"],
                "val_love_f1": val_metrics["love"]["f1"],
                "val_surprise_f1": val_metrics["surprise"]["f1"],
                "is_selected": False,
                "validation_metrics": val_metrics,
            }
            rows.append(row)
            key = selection_key(val_metrics)
            if key > best_key:
                best_key = key
                best_pack = {
                    "row_index": len(rows) - 1,
                    "vectorizer": copy.deepcopy(vectorizer),
                    "classifier": copy.deepcopy(clf),
                    "spec": spec,
                    "vec_cfg": vec_cfg,
                    "vocab_size": vocab_size,
                    "url_token_in_vocab": url_in_vocab,
                    "val_pred": val_pred,
                    "val_metrics": val_metrics,
                }
            print(
                f"[val] #{run_id:03d} {spec['model_family']:9s} {spec['weighting']:24s} "
                f"ngram={vec_cfg['ngram_range']} min_df={vec_cfg['min_df']} "
                f"stop={vec_cfg['stop_words']} max_f={vec_cfg['max_features']} "
                f"macro_f1={val_metrics['macro_f1']:.4f} bal_acc={val_metrics['balanced_accuracy']:.4f}"
            )

    if best_pack is None:
        raise RuntimeError("No baseline candidates were trained.")

    rows[best_pack["row_index"]]["is_selected"] = True
    ranked = sorted(rows, key=lambda r: (r["val_macro_f1"], r["val_balanced_accuracy"]), reverse=True)

    # Freeze selection, then load test exactly once.
    test_texts, y_test = load_xy(PROCESSED_DIR / "test_clean.csv")
    test_loaded = True
    if len(test_texts) != 2000:
        raise RuntimeError(f"Unexpected test size: {len(test_texts)}")
    x_test = best_pack["vectorizer"].transform(test_texts)
    test_pred = best_pack["classifier"].predict(x_test)
    test_metrics = compute_split_metrics(y_test, test_pred)
    test_evaluation_count = prior_test_evaluations + 1

    artifact = {
        "vectorizer": best_pack["vectorizer"],
        "classifier": best_pack["classifier"],
        "label_map": LABEL_MAP,
        "random_seed": RANDOM_SEED,
        "token_pattern": TOKEN_PATTERN,
        "vectorizer_config": cfg_public(best_pack["vec_cfg"]),
        "model_family": best_pack["spec"]["model_family"],
        "display_name": best_pack["spec"]["display_name"],
        "weighting": best_pack["spec"]["weighting"],
        "selection_rule": "max validation macro_f1, then max validation balanced_accuracy",
    }
    artifact_path = MODELS_DIR / "baseline_best.joblib"
    joblib.dump(artifact, artifact_path)
    joblib.dump(best_pack["vectorizer"], MODELS_DIR / "tfidf_vectorizer.joblib")

    family_dest = {
        "logreg": MODELS_DIR / "tfidf_logreg.joblib",
        "linearsvm": MODELS_DIR / "tfidf_linearsvm.joblib",
        "mnb": MODELS_DIR / "tfidf_mnb.joblib",
    }

    # Persist the best validation model of each family (train+val only; test untouched).
    best_per_family: list[dict[str, Any]] = []
    for family in ("logreg", "linearsvm", "mnb"):
        fam_rows = [r for r in ranked if r["model_family"] == family]
        best_per_family.append(fam_rows[0])
        dest = family_dest[family]
        if family == best_pack["spec"]["model_family"]:
            joblib.dump(artifact, dest)
            continue
        fam_vec_cfg = fam_rows[0]["vectorizer"]
        fam_vec = make_vectorizer({
            **fam_vec_cfg,
            "ngram_range": tuple(fam_vec_cfg["ngram_range"]),
        })
        fam_x = fam_vec.fit_transform(train_texts)
        fam_spec = next(
            s for s in classifier_specs(RANDOM_SEED)
            if s["model_family"] == family and s["weighting"] == fam_rows[0]["weighting"]
        )
        fam_clf = fam_spec["builder"]()
        fam_kwargs: dict[str, Any] = {}
        if fam_spec["use_balanced_sample_weight"]:
            fam_kwargs["sample_weight"] = compute_sample_weight("balanced", y_train)
        fam_clf.fit(fam_x, y_train, **fam_kwargs)
        joblib.dump(
            {
                "vectorizer": fam_vec,
                "classifier": fam_clf,
                "label_map": LABEL_MAP,
                "model_family": family,
                "weighting": fam_rows[0]["weighting"],
                "vectorizer_config": fam_vec_cfg,
                "validation_macro_f1": fam_rows[0]["val_macro_f1"],
                "note": "Best of this family on validation; not evaluated on test unless it is the global winner.",
            },
            dest,
        )

    fig_macro = FIGURES_DIR / "09_baseline_val_macro_f1.png"
    fig_perclass = FIGURES_DIR / "10_baseline_per_class_f1.png"
    fig_cm = FIGURES_DIR / "11_baseline_confusion_matrices.png"
    plot_val_macro_f1(rows, fig_macro)
    plot_per_class_f1(best_pack["val_metrics"], test_metrics, fig_perclass)
    plot_confusion_matrices(best_pack["val_metrics"], test_metrics, fig_cm)

    selected_public = {
        "run_id": rows[best_pack["row_index"]]["run_id"],
        "model_family": best_pack["spec"]["model_family"],
        "display_name": best_pack["spec"]["display_name"],
        "weighting": best_pack["spec"]["weighting"],
        "vectorizer": cfg_public(best_pack["vec_cfg"]),
        "vocab_size": best_pack["vocab_size"],
        "url_token_in_vocab": best_pack["url_token_in_vocab"],
        "artifact_path": str(artifact_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "validation_metrics": best_pack["val_metrics"],
        "test_metrics": test_metrics,
    }

    report: dict[str, Any] = {
        "project": "EMOTIS — SMS Emotion Analyzer",
        "phase": "Phase 2 — TF-IDF Baseline Training",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": RANDOM_SEED,
        "token_pattern": TOKEN_PATTERN,
        "n_train": len(train_texts),
        "n_validation": len(val_texts),
        "n_test": len(test_texts),
        "n_candidates": len(rows),
        "selection_rule": "max validation macro_f1, then max validation balanced_accuracy",
        "test_used_for_tuning": False,
        "test_loaded_before_selection": False,
        "test_evaluation_count": test_evaluation_count,
        "selected": selected_public,
        "best_per_family": [
            {k: r[k] for k in (
                "run_id", "model_family", "display_name", "weighting", "vectorizer",
                "val_macro_f1", "val_balanced_accuracy", "val_love_f1", "val_surprise_f1",
            )}
            for r in best_per_family
        ],
        "default_vectorizer_results": [
            {k: r[k] for k in (
                "run_id", "model_family", "display_name", "weighting",
                "val_macro_f1", "val_balanced_accuracy", "val_love_f1", "val_surprise_f1",
            )}
            for r in rows if r["is_default_vectorizer"]
        ],
        "top_candidates": [
            {k: r[k] for k in (
                "run_id", "model_family", "display_name", "weighting", "vectorizer",
                "val_macro_f1", "val_balanced_accuracy", "is_selected",
            )}
            for r in ranked[:15]
        ],
        "all_validation_results": [
            {k: r[k] for k in (
                "run_id", "model_family", "display_name", "weighting", "vectorizer",
                "is_default_vectorizer", "vocab_size", "url_token_in_vocab",
                "val_macro_f1", "val_balanced_accuracy", "val_accuracy",
                "val_weighted_f1", "val_love_f1", "val_surprise_f1", "is_selected",
            )}
            for r in rows
        ],
        "outputs": {
            "baseline_best": "models/baseline_best.joblib",
            "tfidf_vectorizer": "models/tfidf_vectorizer.joblib",
            "tfidf_logreg": "models/tfidf_logreg.joblib",
            "tfidf_linearsvm": "models/tfidf_linearsvm.joblib",
            "tfidf_mnb": "models/tfidf_mnb.joblib",
            "baseline_report_json": "reports/baseline_report.json",
            "baseline_report_md": "reports/baseline_report.md",
            "figure_val_macro_f1": "reports/figures/09_baseline_val_macro_f1.png",
            "figure_per_class_f1": "reports/figures/10_baseline_per_class_f1.png",
            "figure_confusion": "reports/figures/11_baseline_confusion_matrices.png",
        },
    }

    (REPORTS_DIR / "baseline_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    write_markdown(report, REPORTS_DIR / "baseline_report.md")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--unlock-test-evaluation",
        action="store_true",
        help="Re-score the locked test set and overwrite Phase 2 outputs.",
    )
    cli = parser.parse_args()
    try:
        result = run_training(allow_test_evaluation=cli.unlock_test_evaluation)
    except TestSetLockedError as exc:
        raise SystemExit(f"[TEST SET LOCKED] {exc}")
    sel = result["selected"]
    print(
        f"[BASELINE COMPLETE] winner={sel['display_name']} {sel['weighting']} "
        f"val_macro_f1={sel['validation_metrics']['macro_f1']:.4f} "
        f"test_macro_f1={sel['test_metrics']['macro_f1']:.4f} "
        f"test_evals={result['test_evaluation_count']}"
    )
