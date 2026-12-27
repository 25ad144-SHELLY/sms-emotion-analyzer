"""Train and compare sparse TF-IDF V2 baselines using validation only."""

from __future__ import annotations

import csv
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC
from sklearn.utils.class_weight import compute_sample_weight


BASE_DIR = Path(__file__).resolve().parent
SAMPLE_DIR = BASE_DIR / "sampled"
OUTPUT_DIR = BASE_DIR / "baseline"
LABELS = ("0", "1", "2", "3", "4", "5")
EMOTIONS = ("sadness", "joy", "love", "anger", "fear", "surprise")
LABEL_NAMES = dict(zip(LABELS, EMOTIONS))
RANDOM_SEED = 42
VECTORIZER_CONFIG = {
    "ngram_range": [1, 2],
    "min_df": 2,
    "sublinear_tf": True,
    "lowercase": True,
    "dtype": "float32",
    "stop_words": None,
}


def current_working_set_mb() -> float | None:
    """Return this process' current Windows working set, if available."""
    try:
        import ctypes
        from ctypes import wintypes

        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        get_current_process = ctypes.windll.kernel32.GetCurrentProcess
        get_current_process.restype = wintypes.HANDLE
        get_process_memory_info = ctypes.windll.psapi.GetProcessMemoryInfo
        get_process_memory_info.argtypes = (
            wintypes.HANDLE,
            ctypes.POINTER(ProcessMemoryCounters),
            wintypes.DWORD,
        )
        get_process_memory_info.restype = wintypes.BOOL
        succeeded = get_process_memory_info(
            get_current_process(), ctypes.byref(counters), counters.cb
        )
        if not succeeded:
            return None
        return counters.WorkingSetSize / (1024 * 1024)
    except (AttributeError, OSError):
        return None


def load_split(path: Path) -> tuple[list[str], np.ndarray]:
    texts: list[str] = []
    labels: list[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != ["text", "label"]:
            raise ValueError(f"Unexpected schema in {path}: {reader.fieldnames}")
        for row_number, row in enumerate(reader, start=2):
            text = row.get("text")
            label = row.get("label")
            if text is None or not text.strip():
                raise ValueError(f"Empty text in {path} at row {row_number}")
            if label not in LABEL_NAMES:
                raise ValueError(f"Unknown label {label!r} in {path} at row {row_number}")
            texts.append(text)
            labels.append(label)
    return texts, np.asarray(labels, dtype=str)


def sparse_size_mb(matrix: csr_matrix) -> float:
    return (
        matrix.data.nbytes + matrix.indices.nbytes + matrix.indptr.nbytes
    ) / (1024 * 1024)


def evaluate_model(
    model: Any, x_validation: csr_matrix, y_validation: np.ndarray
) -> dict[str, Any]:
    predictions = model.predict(x_validation)
    precision, recall, f1, support = precision_recall_fscore_support(
        y_validation,
        predictions,
        labels=list(LABELS),
        average=None,
        zero_division=0,
    )
    per_class = {
        LABEL_NAMES[label]: {
            "precision": float(precision[index]),
            "recall": float(recall[index]),
            "f1": float(f1[index]),
            "support": int(support[index]),
        }
        for index, label in enumerate(LABELS)
    }
    return {
        "accuracy": float(accuracy_score(y_validation, predictions)),
        "macro_f1": float(
            f1_score(y_validation, predictions, labels=list(LABELS), average="macro", zero_division=0)
        ),
        "weighted_f1": float(
            f1_score(y_validation, predictions, labels=list(LABELS), average="weighted", zero_division=0)
        ),
        "balanced_accuracy": float(
            balanced_accuracy_score(y_validation, predictions)
        ),
        "per_class": per_class,
        "confusion_matrix": confusion_matrix(
            y_validation, predictions, labels=list(LABELS)
        ).tolist(),
    }


def save_confusion_matrix(
    values: list[list[int]], title: str, path: Path
) -> None:
    figure, axis = plt.subplots(figsize=(7.4, 6.3))
    image = axis.imshow(values, cmap="Blues")
    figure.colorbar(image, ax=axis, fraction=0.046, pad=0.04)
    axis.set(
        xticks=range(len(EMOTIONS)),
        yticks=range(len(EMOTIONS)),
        xticklabels=EMOTIONS,
        yticklabels=EMOTIONS,
        xlabel="Predicted emotion",
        ylabel="True emotion",
        title=title,
    )
    plt.setp(axis.get_xticklabels(), rotation=35, ha="right", rotation_mode="anchor")
    threshold = max(max(row) for row in values) / 2
    for row_index, row in enumerate(values):
        for column_index, count in enumerate(row):
            axis.text(
                column_index,
                row_index,
                f"{count:,}",
                ha="center",
                va="center",
                color="white" if count > threshold else "black",
                fontsize=8,
            )
    figure.tight_layout()
    figure.savefig(path, dpi=160)
    plt.close(figure)


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    memory_checkpoints: dict[str, float | None] = {
        "process_start": current_working_set_mb()
    }
    started = time.perf_counter()

    x_train_text, y_train = load_split(SAMPLE_DIR / "train.csv")
    x_validation_text, y_validation = load_split(SAMPLE_DIR / "validation.csv")
    memory_checkpoints["after_loading_train_and_validation"] = current_working_set_mb()

    if set(y_train) != set(LABELS) or set(y_validation) != set(LABELS):
        raise ValueError("Both training and validation splits must contain all six labels.")

    vectorizer_started = time.perf_counter()
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=2,
        sublinear_tf=True,
        lowercase=True,
        dtype=np.float32,
    )
    x_train = vectorizer.fit_transform(x_train_text).tocsr()
    x_validation = vectorizer.transform(x_validation_text).tocsr()
    vectorizer_seconds = time.perf_counter() - vectorizer_started
    memory_checkpoints["after_sparse_tfidf"] = current_working_set_mb()
    tfidf_memory_mb = sparse_size_mb(x_train) + sparse_size_mb(x_validation)

    models: list[tuple[str, Any, np.ndarray | None]] = [
        (
            "linear_svm_balanced",
            LinearSVC(
                C=1.0,
                class_weight="balanced",
                max_iter=4000,
                dual="auto",
                random_state=RANDOM_SEED,
            ),
            None,
        ),
        (
            "logistic_regression_balanced",
            LogisticRegression(
                solver="lbfgs",
                max_iter=2000,
                class_weight="balanced",
                random_state=RANDOM_SEED,
            ),
            None,
        ),
        (
            "multinomial_nb_balanced",
            MultinomialNB(),
            compute_sample_weight(class_weight="balanced", y=y_train),
        ),
    ]
    results: dict[str, dict[str, Any]] = {}
    timings: dict[str, dict[str, float | None]] = {}

    for name, model, sample_weight in models:
        training_started = time.perf_counter()
        if sample_weight is None:
            model.fit(x_train, y_train)
        else:
            model.fit(x_train, y_train, sample_weight=sample_weight)
        fit_seconds = time.perf_counter() - training_started

        evaluation_started = time.perf_counter()
        metrics = evaluate_model(model, x_validation, y_validation)
        evaluation_seconds = time.perf_counter() - evaluation_started
        results[name] = metrics
        timings[name] = {
            "fit_seconds": fit_seconds,
            "validation_evaluation_seconds": evaluation_seconds,
            "working_set_mb_after_fit": current_working_set_mb(),
        }
        joblib.dump(model, OUTPUT_DIR / f"{name}.joblib", compress=3)
        save_confusion_matrix(
            metrics["confusion_matrix"],
            f"{name.replace('_', ' ').title()} — Validation",
            OUTPUT_DIR / f"{name}_validation_confusion.png",
        )
        with (OUTPUT_DIR / f"{name}_validation_confusion.csv").open(
            "w", encoding="utf-8", newline=""
        ) as destination:
            writer = csv.writer(destination)
            writer.writerow(["true_label", *EMOTIONS])
            for emotion, row in zip(EMOTIONS, metrics["confusion_matrix"]):
                writer.writerow([emotion, *row])

    joblib.dump(vectorizer, OUTPUT_DIR / "tfidf_vectorizer.joblib", compress=3)
    elapsed_seconds = time.perf_counter() - started
    memory_checkpoints["after_all_models"] = current_working_set_mb()

    selected_name = max(
        results,
        key=lambda name: (
            results[name]["macro_f1"],
            results[name]["balanced_accuracy"],
        ),
    )
    summary: dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": RANDOM_SEED,
        "train_file": "sampled/train.csv",
        "validation_file": "sampled/validation.csv",
        "test_file_loaded_or_evaluated": False,
        "selection_rule": "highest validation Macro F1, then validation Balanced Accuracy",
        "selected_validation_model": selected_name,
        "n_train": len(y_train),
        "n_validation": len(y_validation),
        "train_class_counts": {
            LABEL_NAMES[label]: int(count)
            for label, count in sorted(Counter(y_train).items())
        },
        "validation_class_counts": {
            LABEL_NAMES[label]: int(count)
            for label, count in sorted(Counter(y_validation).items())
        },
        "label_order": [
            {"id": label, "emotion": LABEL_NAMES[label]} for label in LABELS
        ],
        "tfidf": {
            **VECTORIZER_CONFIG,
            "vocabulary_size": len(vectorizer.vocabulary_),
            "train_matrix_shape": list(x_train.shape),
            "validation_matrix_shape": list(x_validation.shape),
            "combined_sparse_matrix_mb": tfidf_memory_mb,
            "vectorizer_fit_and_transform_seconds": vectorizer_seconds,
        },
        "timings_and_memory": {
            "total_pipeline_seconds": elapsed_seconds,
            "working_set_checkpoints_mb": memory_checkpoints,
            "per_model": timings,
            "memory_note": (
                "Working-set memory is sampled at phase checkpoints on Windows, "
                "not continuously. Sparse-matrix memory is calculated from CSR "
                "data/index buffers."
            ),
        },
        "models": results,
    }
    (OUTPUT_DIR / "validation_metrics.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    write_comparison_report(summary)
    print(
        f"Completed {len(models)} V2 baselines. Validation-selected model: "
        f"{selected_name}. Test split was not loaded."
    )


def write_comparison_report(summary: dict[str, Any]) -> None:
    rows = summary["models"]
    ranking = sorted(
        rows,
        key=lambda name: (
            rows[name]["macro_f1"],
            rows[name]["balanced_accuracy"],
        ),
        reverse=True,
    )
    lines = [
        "# EMOTIS V2 Baseline Validation Report",
        "",
        f"Generated: {summary['generated_at_utc']}",
        "",
        "## Evaluation protocol",
        "",
        "- TF-IDF is fitted on V2 training text only; the validation split is transformed.",
        "- The test split was not loaded, evaluated, or used for selection.",
        "- Word unigrams and bigrams use sparse CSR matrices and float32 TF-IDF values.",
        "- Linear SVM and Logistic Regression use balanced class weights; Multinomial "
        "Naive Bayes receives balanced sample weights.",
        "- The validation winner is selected by Macro F1, then Balanced Accuracy.",
        "- This is baseline comparison only; no hyperparameter tuning was performed.",
        "",
        f"Training rows: {summary['n_train']:,}",
        f"Validation rows: {summary['n_validation']:,}",
        f"Vocabulary features: {summary['tfidf']['vocabulary_size']:,}",
        f"Combined sparse matrix size: {summary['tfidf']['combined_sparse_matrix_mb']:.1f} MiB",
        f"TF-IDF build time: {summary['tfidf']['vectorizer_fit_and_transform_seconds']:.2f} s",
        f"Total runtime: {summary['timings_and_memory']['total_pipeline_seconds']:.2f} s",
        f"Validation-selected model: **{summary['selected_validation_model']}**",
        "",
        "## Validation comparison",
        "",
        "| Model | Accuracy | Macro F1 | Weighted F1 | Balanced Accuracy | Fit seconds |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name in ranking:
        metrics = rows[name]
        lines.append(
            f"| {name} | {metrics['accuracy']:.4f} | {metrics['macro_f1']:.4f} | "
            f"{metrics['weighted_f1']:.4f} | {metrics['balanced_accuracy']:.4f} | "
            f"{summary['timings_and_memory']['per_model'][name]['fit_seconds']:.2f} |"
        )

    lines.extend(["", "## Per-class validation metrics"])
    for name in ranking:
        lines.extend(
            [
                "",
                f"### {name}",
                "",
                "| Emotion | Precision | Recall | F1 | Support |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for emotion in EMOTIONS:
            item = rows[name]["per_class"][emotion]
            lines.append(
                f"| {emotion} | {item['precision']:.4f} | {item['recall']:.4f} | "
                f"{item['f1']:.4f} | {item['support']:,} |"
            )
        lines.append(
            f"Confusion matrix: `{name}_validation_confusion.png` "
            f"(counts also saved as `{name}_validation_confusion.csv`)."
        )

    memory_values = [
        value
        for value in summary["timings_and_memory"]["working_set_checkpoints_mb"].values()
        if value is not None
    ]
    if memory_values:
        lines.extend(
            [
                "",
                "## Memory",
                "",
                "Sampled process working set at recorded phase checkpoints: "
                f"{min(memory_values):.1f}–{max(memory_values):.1f} MiB. "
                "This is checkpoint sampling rather than a continuously measured peak. "
                "CSR matrix buffer size is reported separately above.",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "## Memory",
                "",
                "Process working-set measurement was unavailable; the CSR matrix "
                "buffer size is reported above.",
            ]
        )
    lines.extend(
        [
            "",
            "## Artifacts",
            "",
            "- `validation_metrics.json`: complete scalar, per-class, timing, memory, "
            "and confusion-matrix metrics.",
            "- `tfidf_vectorizer.joblib` and one `.joblib` classifier per model.",
            "- One validation confusion-matrix PNG and CSV per model.",
            "",
            "No V2 test metrics are reported. Do not compare test performance until "
            "the model and configuration are frozen.",
        ]
    )
    (OUTPUT_DIR / "comparison_report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
