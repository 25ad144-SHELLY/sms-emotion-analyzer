"""Compare sparse TF-IDF feature spaces and tune Linear SVM C on validation."""

from __future__ import annotations

import csv
import gc
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.base import BaseEstimator
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC


BASE_DIR = Path(__file__).resolve().parent
SAMPLE_DIR = BASE_DIR / "sampled"
BASELINE_DIR = BASE_DIR / "baseline"
OUTPUT_DIR = BASE_DIR / "optimization"
LABEL_IDS = ("0", "1", "2", "3", "4", "5")
EMOTIONS = ("sadness", "joy", "love", "anger", "fear", "surprise")
LABEL_NAMES = dict(zip(LABEL_IDS, EMOTIONS))
SVM_C_VALUES = (0.1, 0.5, 1.0, 2.0)
SEED = 42
WORD_12 = "word_1_2"
WORD_13 = "word_1_3"
CHAR_25 = "char_2_5"
CHAR_35 = "char_3_5"
BASELINE_METRICS_PATH = BASELINE_DIR / "validation_metrics.json"


def current_memory_mb() -> dict[str, float | None]:
    """Return current and peak process working set where Windows exposes it."""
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
        if not get_process_memory_info(
            get_current_process(), ctypes.byref(counters), counters.cb
        ):
            return {"working_set_mb": None, "peak_working_set_mb": None}
        return {
            "working_set_mb": counters.WorkingSetSize / (1024 * 1024),
            "peak_working_set_mb": counters.PeakWorkingSetSize / (1024 * 1024),
        }
    except (AttributeError, OSError):
        return {"working_set_mb": None, "peak_working_set_mb": None}


def read_split(path: Path) -> tuple[list[str], np.ndarray]:
    texts: list[str] = []
    labels: list[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != ["text", "label"]:
            raise ValueError(f"Unexpected schema in {path}: {reader.fieldnames}")
        for line_number, row in enumerate(reader, start=2):
            text = row.get("text")
            label = row.get("label")
            if text is None or not text.strip():
                raise ValueError(f"Empty text in {path} at line {line_number}")
            if label not in LABEL_NAMES:
                raise ValueError(f"Unknown label {label!r} in {path} at line {line_number}")
            texts.append(text)
            labels.append(label)
    return texts, np.asarray(labels, dtype=str)


def vectorizer(name: str) -> TfidfVectorizer:
    if name in {WORD_12, WORD_13}:
        ngram_range = (1, 2) if name == WORD_12 else (1, 3)
        return TfidfVectorizer(
            analyzer="word",
            ngram_range=ngram_range,
            min_df=2,
            sublinear_tf=True,
            lowercase=True,
            dtype=np.float32,
        )
    if name in {CHAR_25, CHAR_35}:
        ngram_range = (2, 5) if name == CHAR_25 else (3, 5)
        return TfidfVectorizer(
            analyzer="char",
            ngram_range=ngram_range,
            min_df=2,
            sublinear_tf=True,
            lowercase=True,
            dtype=np.float32,
        )
    raise ValueError(f"Unknown vectorizer configuration: {name}")


def describe_feature(name: str, word: str | None = None, char: str | None = None) -> dict[str, Any]:
    if name == WORD_12:
        return {"name": name, "analyzer": "word", "ngram_range": [1, 2]}
    if name == WORD_13:
        return {"name": name, "analyzer": "word", "ngram_range": [1, 3]}
    if name == CHAR_25:
        return {"name": name, "analyzer": "char", "ngram_range": [2, 5]}
    if name == CHAR_35:
        return {"name": name, "analyzer": "char", "ngram_range": [3, 5]}
    if name == "combined":
        if word is None or char is None:
            raise ValueError("Combined features require the selected word and char configs.")
        return {
            "name": f"combined_{word}_{char}",
            "analyzer": "word+char",
            "word_config": word,
            "char_config": char,
        }
    raise ValueError(f"Unknown feature configuration: {name}")


def make_extractor(spec: dict[str, Any]) -> BaseEstimator:
    if spec["analyzer"] == "word+char":
        return FeatureUnion(
            [
                ("word", vectorizer(spec["word_config"])),
                ("char", vectorizer(spec["char_config"])),
            ],
            n_jobs=1,
        )
    return vectorizer(spec["name"])


def matrix_size_mb(matrix: csr_matrix) -> float:
    return (
        matrix.data.nbytes + matrix.indices.nbytes + matrix.indptr.nbytes
    ) / (1024 * 1024)


def compute_metrics(
    model: LinearSVC, x_validation: csr_matrix, y_validation: np.ndarray
) -> dict[str, Any]:
    predictions = model.predict(x_validation)
    precision, recall, f1, support = precision_recall_fscore_support(
        y_validation,
        predictions,
        labels=list(LABEL_IDS),
        average=None,
        zero_division=0,
    )
    return {
        "accuracy": float(accuracy_score(y_validation, predictions)),
        "macro_f1": float(
            f1_score(
                y_validation,
                predictions,
                labels=list(LABEL_IDS),
                average="macro",
                zero_division=0,
            )
        ),
        "balanced_accuracy": float(
            balanced_accuracy_score(y_validation, predictions)
        ),
        "per_class": {
            LABEL_NAMES[label]: {
                "precision": float(precision[index]),
                "recall": float(recall[index]),
                "f1": float(f1[index]),
                "support": int(support[index]),
            }
            for index, label in enumerate(LABEL_IDS)
        },
        "confusion_matrix": confusion_matrix(
            y_validation, predictions, labels=list(LABEL_IDS)
        ).tolist(),
    }


def fit_feature_space(
    spec: dict[str, Any],
    train_texts: list[str],
    validation_texts: list[str],
) -> tuple[BaseEstimator, csr_matrix, csr_matrix, float]:
    extractor = make_extractor(spec)
    started = time.perf_counter()
    train_matrix = extractor.fit_transform(train_texts).tocsr()
    validation_matrix = extractor.transform(validation_texts).tocsr()
    vectorization_seconds = time.perf_counter() - started
    return extractor, train_matrix, validation_matrix, vectorization_seconds


def train_at_c(
    x_train: csr_matrix,
    x_validation: csr_matrix,
    y_train: np.ndarray,
    y_validation: np.ndarray,
    c_value: float,
) -> tuple[LinearSVC, dict[str, Any], float, float]:
    model = LinearSVC(
        C=c_value,
        class_weight="balanced",
        max_iter=4000,
        dual="auto",
        random_state=SEED,
    )
    started = time.perf_counter()
    model.fit(x_train, y_train)
    fit_seconds = time.perf_counter() - started
    started = time.perf_counter()
    metrics = compute_metrics(model, x_validation, y_validation)
    predict_seconds = time.perf_counter() - started
    return model, metrics, fit_seconds, predict_seconds


def baseline_records() -> tuple[dict[str, Any], dict[str, Any]]:
    if not BASELINE_METRICS_PATH.is_file():
        raise FileNotFoundError(
            "The completed baseline metrics are required; expected "
            f"{BASELINE_METRICS_PATH}"
        )
    with BASELINE_METRICS_PATH.open(encoding="utf-8") as source:
        baseline = json.load(source)
    if baseline.get("test_file_loaded_or_evaluated") is not False:
        raise ValueError("Baseline record does not confirm that its test split was untouched.")
    if baseline.get("selected_validation_model") != "linear_svm_balanced":
        raise ValueError("Unexpected saved baseline winner; review baseline artifacts first.")
    if not (BASELINE_DIR / "linear_svm_balanced.joblib").is_file() or not (
        BASELINE_DIR / "tfidf_vectorizer.joblib"
    ).is_file():
        raise FileNotFoundError("Saved baseline model or vectorizer is missing.")
    return baseline, baseline["models"]["linear_svm_balanced"]


def result_row(
    feature_name: str,
    spec: dict[str, Any],
    metrics: dict[str, Any],
    c_value: float,
    fit_seconds: float,
    prediction_seconds: float,
    vectorization_seconds: float,
    sparse_mb: float,
    memory: dict[str, float | None],
    source: str,
) -> dict[str, Any]:
    return {
        "feature": feature_name,
        "feature_spec": spec,
        "C": c_value,
        "accuracy": metrics["accuracy"],
        "macro_f1": metrics["macro_f1"],
        "balanced_accuracy": metrics["balanced_accuracy"],
        "per_class": metrics["per_class"],
        "confusion_matrix": metrics["confusion_matrix"],
        "fit_seconds": fit_seconds,
        "prediction_seconds": prediction_seconds,
        "vectorization_seconds": vectorization_seconds,
        "sparse_matrices_mb": sparse_mb,
        "memory_mb": memory,
        "metrics_source": source,
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = [
        "feature",
        "C",
        "accuracy",
        "macro_f1",
        "balanced_accuracy",
        "fit_seconds",
        "prediction_seconds",
        "vectorization_seconds",
        "sparse_matrices_mb",
        *(f"{emotion}_f1" for emotion in EMOTIONS),
        "metrics_source",
    ]
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            flattened = {
                key: row[key]
                for key in fields
                if key in row
            }
            flattened.update(
                {
                    f"{emotion}_f1": row["per_class"][emotion]["f1"]
                    for emotion in EMOTIONS
                }
            )
            writer.writerow(flattened)


def save_selected_confusion(row: dict[str, Any]) -> None:
    matrix = row["confusion_matrix"]
    csv_path = OUTPUT_DIR / "selected_validation_confusion.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["true_label", *EMOTIONS])
        for emotion, values in zip(EMOTIONS, matrix):
            writer.writerow([emotion, *values])

    figure, axis = plt.subplots(figsize=(7.4, 6.3))
    image = axis.imshow(matrix, cmap="Blues")
    figure.colorbar(image, ax=axis, fraction=0.046, pad=0.04)
    axis.set(
        xticks=range(len(EMOTIONS)),
        yticks=range(len(EMOTIONS)),
        xticklabels=EMOTIONS,
        yticklabels=EMOTIONS,
        xlabel="Predicted emotion",
        ylabel="True emotion",
        title=f"Selected validation model: {row['feature']} (C={row['C']})",
    )
    plt.setp(axis.get_xticklabels(), rotation=35, ha="right", rotation_mode="anchor")
    threshold = max(max(values) for values in matrix) / 2
    for row_index, values in enumerate(matrix):
        for column_index, count in enumerate(values):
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
    figure.savefig(OUTPUT_DIR / "selected_validation_confusion.png", dpi=160)
    plt.close(figure)


def main() -> None:
    if OUTPUT_DIR.exists() and any(OUTPUT_DIR.iterdir()):
        raise FileExistsError(
            f"{OUTPUT_DIR} already contains files; refusing to overwrite optimization results."
        )
    OUTPUT_DIR.mkdir(exist_ok=True)
    started = time.perf_counter()
    memory_log: dict[str, dict[str, float | None]] = {
        "process_start": current_memory_mb()
    }

    baseline, baseline_metrics = baseline_records()
    train_texts, y_train = read_split(SAMPLE_DIR / "train.csv")
    validation_texts, y_validation = read_split(SAMPLE_DIR / "validation.csv")
    if set(y_train) != set(LABEL_IDS) or set(y_validation) != set(LABEL_IDS):
        raise ValueError("Training and validation splits must each contain all six classes.")
    memory_log["after_loading_train_and_validation"] = current_memory_mb()

    feature_rows: list[dict[str, Any]] = []
    baseline_spec = describe_feature(WORD_12)
    baseline_timings = baseline["timings_and_memory"]["per_model"][
        "linear_svm_balanced"
    ]
    feature_rows.append(
        result_row(
            WORD_12,
            baseline_spec,
            baseline_metrics,
            1.0,
            float(baseline_timings["fit_seconds"]),
            float(baseline_timings["validation_evaluation_seconds"]),
            float(baseline["tfidf"]["vectorizer_fit_and_transform_seconds"]),
            float(baseline["tfidf"]["combined_sparse_matrix_mb"]),
            {
                "working_set_mb": baseline["timings_and_memory"][
                    "working_set_checkpoints_mb"
                ]["after_sparse_tfidf"],
                "peak_working_set_mb": None,
            },
            "saved Phase 2 baseline; not retrained",
        )
    )

    best_word = WORD_12
    best_char: str | None = None
    for name in (WORD_13, CHAR_25, CHAR_35):
        spec = describe_feature(name)
        feature_started = time.perf_counter()
        extractor, x_train, x_validation, vector_seconds = fit_feature_space(
            spec, train_texts, validation_texts
        )
        memory_log[f"after_{name}_vectorization"] = current_memory_mb()
        sparse_mb = matrix_size_mb(x_train) + matrix_size_mb(x_validation)
        _, metrics, fit_seconds, predict_seconds = train_at_c(
            x_train, x_validation, y_train, y_validation, 1.0
        )
        memory_log[f"after_{name}_fit"] = current_memory_mb()
        feature_rows.append(
            result_row(
                name,
                spec,
                metrics,
                1.0,
                fit_seconds,
                predict_seconds,
                vector_seconds,
                sparse_mb,
                memory_log[f"after_{name}_fit"],
                f"trained in Phase 3; total feature stage {time.perf_counter() - feature_started:.2f}s",
            )
        )
        if name == WORD_13 and (
            metrics["macro_f1"],
            metrics["balanced_accuracy"],
        ) > next(
            (row["macro_f1"], row["balanced_accuracy"])
            for row in feature_rows
            if row["feature"] == best_word
        ):
            best_word = WORD_13
        if name in {CHAR_25, CHAR_35} and (
            best_char is None
            or (metrics["macro_f1"], metrics["balanced_accuracy"])
            > next(
                (row["macro_f1"], row["balanced_accuracy"])
                for row in feature_rows
                if row["feature"] == best_char
            )
        ):
            best_char = name
        del extractor, x_train, x_validation
        gc.collect()

    if best_char is None:
        raise RuntimeError("Character feature comparison did not produce a result.")
    combined_spec = describe_feature("combined", word=best_word, char=best_char)
    combined_name = combined_spec["name"]
    feature_started = time.perf_counter()
    extractor, x_train, x_validation, vector_seconds = fit_feature_space(
        combined_spec, train_texts, validation_texts
    )
    memory_log["after_combined_vectorization"] = current_memory_mb()
    combined_sparse_mb = matrix_size_mb(x_train) + matrix_size_mb(x_validation)
    _, combined_metrics, fit_seconds, predict_seconds = train_at_c(
        x_train, x_validation, y_train, y_validation, 1.0
    )
    memory_log["after_combined_fit"] = current_memory_mb()
    feature_rows.append(
        result_row(
            combined_name,
            combined_spec,
            combined_metrics,
            1.0,
            fit_seconds,
            predict_seconds,
            vector_seconds,
            combined_sparse_mb,
            memory_log["after_combined_fit"],
            f"trained in Phase 3; components selected on validation; total feature stage {time.perf_counter() - feature_started:.2f}s",
        )
    )
    del extractor, x_train, x_validation
    gc.collect()

    ranked_features = sorted(
        feature_rows,
        key=lambda row: (row["macro_f1"], row["balanced_accuracy"]),
        reverse=True,
    )
    tuned_features = ranked_features[:2]

    c_rows: list[dict[str, Any]] = []
    for feature_row in tuned_features:
        spec = feature_row["feature_spec"]
        name = feature_row["feature"]
        if name == WORD_12:
            extractor = joblib.load(BASELINE_DIR / "tfidf_vectorizer.joblib")
            x_train = extractor.transform(train_texts).tocsr()
            x_validation = extractor.transform(validation_texts).tocsr()
        else:
            extractor, x_train, x_validation, _ = fit_feature_space(
                spec, train_texts, validation_texts
            )
        memory_log[f"after_tuning_{name}_vectorization"] = current_memory_mb()
        sparse_mb = matrix_size_mb(x_train) + matrix_size_mb(x_validation)

        for c_value in SVM_C_VALUES:
            if name == WORD_12 and c_value == 1.0:
                metrics = baseline_metrics
                fit_seconds = float(baseline_timings["fit_seconds"])
                predict_seconds = float(
                    baseline_timings["validation_evaluation_seconds"]
                )
                row_memory = memory_log["after_loading_train_and_validation"]
                source = "saved Phase 2 baseline; not retrained"
            elif c_value == 1.0:
                metrics = feature_row
                fit_seconds = feature_row["fit_seconds"]
                predict_seconds = feature_row["prediction_seconds"]
                row_memory = feature_row["memory_mb"]
                source = "reused feature-comparison C=1 result"
            else:
                _, metrics, fit_seconds, predict_seconds = train_at_c(
                    x_train, x_validation, y_train, y_validation, c_value
                )
                row_memory = current_memory_mb()
                source = "trained in Phase 3"
                memory_log[f"after_{name}_C_{c_value}"] = row_memory
            c_rows.append(
                result_row(
                    name,
                    spec,
                    metrics,
                    c_value,
                    float(fit_seconds),
                    float(predict_seconds),
                    feature_row["vectorization_seconds"],
                    sparse_mb,
                    row_memory,
                    source,
                )
            )
        del extractor, x_train, x_validation
        gc.collect()

    selected = max(
        c_rows,
        key=lambda row: (
            row["macro_f1"],
            row["balanced_accuracy"],
            row["accuracy"],
        ),
    )
    if selected["feature"] == WORD_12:
        selected_extractor = joblib.load(BASELINE_DIR / "tfidf_vectorizer.joblib")
        if selected["C"] == 1.0:
            selected_model = joblib.load(BASELINE_DIR / "linear_svm_balanced.joblib")
        else:
            x_train = selected_extractor.transform(train_texts).tocsr()
            selected_model = LinearSVC(
                C=selected["C"],
                class_weight="balanced",
                max_iter=4000,
                dual="auto",
                random_state=SEED,
            ).fit(x_train, y_train)
            del x_train
    else:
        selected_extractor, x_train, x_validation, _ = fit_feature_space(
            selected["feature_spec"], train_texts, validation_texts
        )
        selected_model = LinearSVC(
            C=selected["C"],
            class_weight="balanced",
            max_iter=4000,
            dual="auto",
            random_state=SEED,
        ).fit(
            x_train, y_train
        )
        del x_train, x_validation
    joblib.dump(selected_extractor, OUTPUT_DIR / "selected_feature_extractor.joblib", compress=3)
    joblib.dump(selected_model, OUTPUT_DIR / "selected_linear_svm.joblib", compress=3)

    write_csv(OUTPUT_DIR / "feature_comparison.csv", feature_rows)
    write_csv(OUTPUT_DIR / "c_sweep.csv", c_rows)
    save_selected_confusion(selected)

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": SEED,
        "train_file": "sampled/train.csv",
        "validation_file": "sampled/validation.csv",
        "test_file_loaded_or_evaluated": False,
        "baseline_retrained": False,
        "selection_rule": "highest validation Macro F1, then Balanced Accuracy, then Accuracy",
        "feature_comparison_method": (
            "Compare the saved Phase 2 word (1,2), C=1 result with new single-space "
            "features at C=1. Select the best word and character configurations by "
            "validation Macro F1 (Balanced Accuracy tie-break) to construct the "
            "combined representation."
        ),
        "c_sweep_method": (
            "Tune C on the two highest-scoring feature representations from the "
            "C=1 comparison; reuse existing C=1 results and evaluate C=0.1, 0.5, "
            "and 2.0 without accessing the test set."
        ),
        "rows": {
            "train": len(y_train),
            "validation": len(y_validation),
        },
        "feature_comparison": feature_rows,
        "c_sweep": c_rows,
        "tuned_feature_names": [row["feature"] for row in tuned_features],
        "selected_model": selected,
        "memory_checkpoints_mb": memory_log,
        "total_runtime_seconds": time.perf_counter() - started,
        "memory_notes": (
            "Sparse matrix sizes are calculated from CSR data/index buffers. "
            "Windows process working-set memory is sampled at phase checkpoints; "
            "it is not a continuous peak trace."
        ),
    }
    (OUTPUT_DIR / "optimization_results.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    write_markdown(report)
    print(
        f"Selected {selected['feature']} with C={selected['C']}: "
        f"validation Macro F1={selected['macro_f1']:.4f}. "
        "The V2 test split was not loaded."
    )


def write_markdown(report: dict[str, Any]) -> None:
    feature_rows = sorted(
        report["feature_comparison"],
        key=lambda row: (row["macro_f1"], row["balanced_accuracy"]),
        reverse=True,
    )
    c_rows = sorted(
        report["c_sweep"],
        key=lambda row: (row["macro_f1"], row["balanced_accuracy"], row["accuracy"]),
        reverse=True,
    )
    lines = [
        "# EMOTIS V2 Phase 3: Feature and SVM Optimization",
        "",
        f"Generated: {report['generated_at_utc']}",
        "",
        "## Protocol",
        "",
        "- Only `sampled/train.csv` and `sampled/validation.csv` were loaded.",
        "- `sampled/test.csv` was not opened, evaluated, or used for selection.",
        "- The saved Phase 2 baseline result and artifacts were reused; the baseline "
        "experiment was not repeated.",
        "- Each vectorizer was fitted on training text only. Feature matrices are "
        "sparse CSR with `float32` values.",
        "- Compare word (1,2), word (1,3), char (2,5), char (3,5), and combined "
        "best-word/best-char representations at C=1.",
        "- Run the requested C sweep over the two highest-scoring feature "
        "representations, reusing C=1 results.",
        "- Select by validation Macro F1; ties use Balanced Accuracy, then Accuracy.",
        "",
        f"Train rows: {report['rows']['train']:,}",
        f"Validation rows: {report['rows']['validation']:,}",
        f"Total runtime: {report['total_runtime_seconds']:.2f} seconds",
        "",
        "## Feature comparison at C=1",
        "",
        "| Feature configuration | Accuracy | Macro F1 | Balanced Accuracy | Sparse matrices (MiB) | Vectorize (s) | Fit (s) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in feature_rows:
        lines.append(
            f"| {row['feature']} | {row['accuracy']:.4f} | {row['macro_f1']:.4f} | "
            f"{row['balanced_accuracy']:.4f} | {row['sparse_matrices_mb']:.1f} | "
            f"{row['vectorization_seconds']:.2f} | {row['fit_seconds']:.2f} |"
        )
    lines.extend(
        [
            "",
            "### Per-class F1 by feature configuration (C=1)",
            "",
            "| Feature configuration | " + " | ".join(EMOTIONS) + " |",
            "|---|" + "---:|" * len(EMOTIONS),
        ]
    )
    for row in feature_rows:
        f1_values = " | ".join(
            f"{row['per_class'][emotion]['f1']:.4f}" for emotion in EMOTIONS
        )
        lines.append(f"| {row['feature']} | {f1_values} |")
    lines.extend(
        [
            "",
            "The combined representation uses the best word and character options "
            "from the preceding C=1 validation comparisons. Its selected component "
            "ranges are included in `optimization_results.json`.",
            "",
            "## C sweep on top feature representations",
            "",
            "| Feature configuration | C | Accuracy | Macro F1 | Balanced Accuracy | Fit (s) |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in c_rows:
        lines.append(
            f"| {row['feature']} | {row['C']:.1f} | {row['accuracy']:.4f} | "
            f"{row['macro_f1']:.4f} | {row['balanced_accuracy']:.4f} | "
            f"{row['fit_seconds']:.2f} |"
        )
    lines.extend(
        [
            "",
            "### Per-class F1 by tuned candidate",
            "",
            "| Feature configuration | C | " + " | ".join(EMOTIONS) + " |",
            "|---:|---:|" + "---:|" * len(EMOTIONS),
        ]
    )
    for row in c_rows:
        f1_values = " | ".join(
            f"{row['per_class'][emotion]['f1']:.4f}" for emotion in EMOTIONS
        )
        lines.append(f"| {row['feature']} | {row['C']:.1f} | {f1_values} |")

    selected = report["selected_model"]
    lines.extend(
        [
            "",
            "## Selected model — validation per-class F1",
            "",
            f"**{selected['feature']} with C={selected['C']}**",
            "",
            "| Emotion | Precision | Recall | F1 | Support |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for emotion, values in selected["per_class"].items():
        lines.append(
            f"| {emotion} | {values['precision']:.4f} | {values['recall']:.4f} | "
            f"{values['f1']:.4f} | {values['support']:,} |"
        )
    lines.extend(
        [
            "",
            "## Memory",
            "",
            "Process working-set samples (MiB) are recorded in "
            "`optimization_results.json`. Sparse matrix sizes are reported for each "
            "feature configuration. Measurements are sampled checkpoints, not a "
            "continuous peak trace.",
            "",
            "## Artifacts",
            "",
            "- `feature_comparison.csv`: five representation comparison.",
            "- `c_sweep.csv`: C values for the two selected feature configurations.",
            "- `optimization_results.json`: complete metrics, per-class scores, "
            "confusion data, timings, and memory checkpoints.",
            "- `selected_linear_svm.joblib` and `selected_feature_extractor.joblib`.",
            "- `selected_validation_confusion.csv` and "
            "`selected_validation_confusion.png`.",
            "",
            "The test set remains locked. Further tuning or final test evaluation "
            "requires a separately approved next step.",
        ]
    )
    (OUTPUT_DIR / "optimization_report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
