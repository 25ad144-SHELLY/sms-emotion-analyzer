"""Evaluate the frozen V2 model once on the held-out test split."""

from __future__ import annotations

import csv
import hashlib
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
OPTIMIZATION_DIR = BASE_DIR / "optimization"
OUTPUT_DIR = BASE_DIR / "final_evaluation"
TEST_PATH = SAMPLE_DIR / "test.csv"
MODEL_PATH = OPTIMIZATION_DIR / "selected_linear_svm.joblib"
EXTRACTOR_PATH = OPTIMIZATION_DIR / "selected_feature_extractor.joblib"
OPTIMIZATION_RESULTS_PATH = OPTIMIZATION_DIR / "optimization_results.json"
LABEL_IDS = ("0", "1", "2", "3", "4", "5")
EMOTIONS = ("sadness", "joy", "love", "anger", "fear", "surprise")
LABEL_NAMES = dict(zip(LABEL_IDS, EMOTIONS))
EXPECTED_SELECTED_FEATURE = "combined_word_1_2_char_3_5"
EXPECTED_C = 1.0
MAX_EXAMPLES_PER_ERROR = 3


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_test_data() -> tuple[list[str], np.ndarray]:
    texts: list[str] = []
    labels: list[str] = []
    with TEST_PATH.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != ["text", "label"]:
            raise ValueError(f"Unexpected test schema: {reader.fieldnames}")
        for line_number, row in enumerate(reader, start=2):
            text = row.get("text")
            label = row.get("label")
            if text is None or not text.strip():
                raise ValueError(f"Empty test message at line {line_number}")
            if label not in LABEL_NAMES:
                raise ValueError(f"Unknown test label {label!r} at line {line_number}")
            texts.append(text)
            labels.append(label)
    if not texts:
        raise ValueError(f"Test split is empty: {TEST_PATH}")
    return texts, np.asarray(labels, dtype=str)


def validate_selected_artifacts(
    model: Any, extractor: Any, optimization_results: dict[str, Any]
) -> None:
    selected = optimization_results.get("selected_model", {})
    if selected.get("feature") != EXPECTED_SELECTED_FEATURE:
        raise ValueError(
            "Optimization results do not identify the requested selected feature: "
            f"{selected.get('feature')!r}"
        )
    if float(selected.get("C", -1)) != EXPECTED_C:
        raise ValueError(
            f"Optimization results do not identify C={EXPECTED_C}: {selected.get('C')!r}"
        )
    if not isinstance(model, LinearSVC):
        raise TypeError(f"Expected a saved LinearSVC, found {type(model).__name__}")
    if model.C != EXPECTED_C or model.class_weight != "balanced":
        raise ValueError(
            f"Unexpected model settings: C={model.C}, class_weight={model.class_weight}"
        )
    if not isinstance(extractor, FeatureUnion):
        raise TypeError(
            f"Expected a saved FeatureUnion, found {type(extractor).__name__}"
        )
    transformers = dict(extractor.transformer_list)
    if set(transformers) != {"word", "char"}:
        raise ValueError(f"Unexpected feature branches: {sorted(transformers)}")
    word = transformers["word"]
    char = transformers["char"]
    if not isinstance(word, TfidfVectorizer) or not isinstance(char, TfidfVectorizer):
        raise TypeError("FeatureUnion must contain two fitted TfidfVectorizer instances.")
    if word.analyzer != "word" or word.ngram_range != (1, 2):
        raise ValueError(
            f"Unexpected word vectorizer: analyzer={word.analyzer}, "
            f"ngram_range={word.ngram_range}"
        )
    if char.analyzer != "char" or char.ngram_range != (3, 5):
        raise ValueError(
            f"Unexpected char vectorizer: analyzer={char.analyzer}, "
            f"ngram_range={char.ngram_range}"
        )


def compute_metrics(
    truth: np.ndarray, predictions: np.ndarray
) -> dict[str, Any]:
    precision, recall, f1, support = precision_recall_fscore_support(
        truth,
        predictions,
        labels=list(LABEL_IDS),
        average=None,
        zero_division=0,
    )
    return {
        "accuracy": float(accuracy_score(truth, predictions)),
        "macro_f1": float(
            f1_score(
                truth,
                predictions,
                labels=list(LABEL_IDS),
                average="macro",
                zero_division=0,
            )
        ),
        "weighted_f1": float(
            f1_score(
                truth,
                predictions,
                labels=list(LABEL_IDS),
                average="weighted",
                zero_division=0,
            )
        ),
        "balanced_accuracy": float(balanced_accuracy_score(truth, predictions)),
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
            truth, predictions, labels=list(LABEL_IDS)
        ).tolist(),
    }


def confusion_pairs(matrix: list[list[int]]) -> list[dict[str, Any]]:
    errors = [
        {
            "true_label": LABEL_IDS[row],
            "true_emotion": EMOTIONS[row],
            "predicted_label": LABEL_IDS[column],
            "predicted_emotion": EMOTIONS[column],
            "count": matrix[row][column],
        }
        for row in range(len(LABEL_IDS))
        for column in range(len(LABEL_IDS))
        if row != column and matrix[row][column] > 0
    ]
    return sorted(errors, key=lambda item: (-item["count"], item["true_emotion"], item["predicted_emotion"]))


def save_confusion_matrix(matrix: list[list[int]]) -> None:
    with (OUTPUT_DIR / "test_confusion_matrix.csv").open(
        "w", encoding="utf-8", newline=""
    ) as output:
        writer = csv.writer(output)
        writer.writerow(["true_label", *EMOTIONS])
        for emotion, values in zip(EMOTIONS, matrix):
            writer.writerow([emotion, *values])

    figure, axis = plt.subplots(figsize=(7.6, 6.5))
    image = axis.imshow(matrix, cmap="Blues")
    figure.colorbar(image, ax=axis, fraction=0.046, pad=0.04)
    axis.set(
        xticks=range(len(EMOTIONS)),
        yticks=range(len(EMOTIONS)),
        xticklabels=EMOTIONS,
        yticklabels=EMOTIONS,
        xlabel="Predicted emotion",
        ylabel="True emotion",
        title="EMOTIS V2 — Independent test confusion matrix",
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
    figure.savefig(OUTPUT_DIR / "test_confusion_matrix.png", dpi=160)
    plt.close(figure)


def write_error_examples(
    texts: list[str],
    truth: np.ndarray,
    predictions: np.ndarray,
    pairs: list[dict[str, Any]],
) -> None:
    with (OUTPUT_DIR / "common_error_examples.csv").open(
        "w", encoding="utf-8", newline=""
    ) as output:
        writer = csv.DictWriter(
            output,
            fieldnames=[
                "true_emotion",
                "predicted_emotion",
                "pair_error_count",
                "text",
            ],
        )
        writer.writeheader()
        for pair in pairs:
            matched = [
                index
                for index, (true_label, predicted_label) in enumerate(
                    zip(truth, predictions)
                )
                if true_label == pair["true_label"]
                and predicted_label == pair["predicted_label"]
            ]
            for index in matched[:MAX_EXAMPLES_PER_ERROR]:
                writer.writerow(
                    {
                        "true_emotion": pair["true_emotion"],
                        "predicted_emotion": pair["predicted_emotion"],
                        "pair_error_count": pair["count"],
                        "text": texts[index],
                    }
                )


def write_report(result: dict[str, Any]) -> None:
    test = result["test_metrics"]
    validation = result["validation_metrics"]
    differences = result["generalization_gaps"]
    lines = [
        "# EMOTIS V2 Phase 4: Independent Test Evaluation",
        "",
        f"Evaluated: {result['evaluated_at_utc']}",
        "",
        "## Evaluation protocol",
        "",
        "- Loaded the frozen selected V2 Linear SVM and saved combined feature extractor.",
        "- Evaluated the held-out test split in one prediction pass.",
        "- Did not fit, retrain, tune, or select using test data.",
        "- The test split was read once; model predictions were generated once.",
        "- Model and extractor SHA-256 values were checked before and after evaluation.",
        "",
        f"Selected model: `{result['selected_model']['feature']}`, "
        f"Linear SVM C={result['selected_model']['C']:.1f}, "
        "class_weight=balanced.",
        f"Test rows: {result['test_rows']:,}",
        "",
        "## Overall performance",
        "",
        "| Metric | Validation | Independent test | Test − validation |",
        "|---|---:|---:|---:|",
    ]
    for key, label in (
        ("accuracy", "Accuracy"),
        ("macro_f1", "Macro F1"),
        ("weighted_f1", "Weighted F1"),
        ("balanced_accuracy", "Balanced Accuracy"),
    ):
        lines.append(
            f"| {label} | {validation[key]:.4f} | {test[key]:.4f} | "
            f"{differences[key]:+.4f} |"
        )
    lines.extend(
        [
            "",
            "## Per-class results",
            "",
            "| Emotion | Test precision | Test recall | Test F1 | Support | Validation F1 | F1 gap |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for emotion in EMOTIONS:
        test_class = test["per_class"][emotion]
        validation_class = validation["per_class"][emotion]
        lines.append(
            f"| {emotion} | {test_class['precision']:.4f} | "
            f"{test_class['recall']:.4f} | {test_class['f1']:.4f} | "
            f"{test_class['support']:,} | {validation_class['f1']:.4f} | "
            f"{test_class['f1'] - validation_class['f1']:+.4f} |"
        )

    lines.extend(
        [
            "",
            "## Most common classification errors",
            "",
            "| True emotion | Predicted as | Count |",
            "|---|---|---:|",
        ]
    )
    for pair in result["common_error_pairs"][:10]:
        lines.append(
            f"| {pair['true_emotion']} | {pair['predicted_emotion']} | {pair['count']:,} |"
        )
    lines.extend(
        [
            "",
            "Representative text examples for common error pairs are in "
            "`common_error_examples.csv`.",
            "",
            "## Confusion matrix",
            "",
            "Counts by true class (rows) and predicted class (columns), in the "
            "order sadness, joy, love, anger, fear, surprise:",
            "",
            "| True \\ Predicted | " + " | ".join(EMOTIONS) + " |",
            "|---|" + "---:|" * len(EMOTIONS),
        ]
    )
    for emotion, row in zip(EMOTIONS, test["confusion_matrix"]):
        lines.append(
            f"| {emotion} | " + " | ".join(f"{count:,}" for count in row) + " |"
        )
    lines.extend(
        [
            "",
            "See `test_confusion_matrix.png` for a plotted matrix.",
            "",
            "## Generalization and overfitting interpretation",
            "",
            result["generalization_interpretation"],
            "",
            "This is an independent split from the same source corpus, not an "
            "external SMS evaluation. Strong held-out results indicate "
            "generalization within this dataset distribution; they do not "
            "establish equivalent performance on real SMS messages.",
            "",
            "## Artifacts",
            "",
            "- `test_metrics.json`: full test and validation metrics, gaps, error pairs, "
            "and artifact integrity checks.",
            "- `test_confusion_matrix.csv` and `test_confusion_matrix.png`.",
            "- `common_error_examples.csv`: up to three representative messages per "
            "observed error pair.",
            "",
            "No V1 files, baseline artifacts, selected model artifacts, or application "
            "files were modified.",
        ]
    )
    (OUTPUT_DIR / "final_test_report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


def main() -> None:
    saved_metrics_path = OUTPUT_DIR / "test_metrics.json"
    saved_report_path = OUTPUT_DIR / "final_test_report.md"
    if saved_metrics_path.is_file() and not saved_report_path.exists():
        with saved_metrics_path.open(encoding="utf-8") as source:
            saved_result = json.load(source)
        if (
            saved_result.get("test_evaluation_passes") != 1
            or saved_result.get("test_predictions_generated") != 1
        ):
            raise ValueError("Saved metrics do not confirm exactly one test evaluation.")
        write_report(saved_result)
        print("Generated the final report from saved metrics; test data was not reloaded.")
        return
    if OUTPUT_DIR.exists() and any(OUTPUT_DIR.iterdir()):
        raise FileExistsError(
            f"{OUTPUT_DIR} already has evaluation output; refusing to evaluate "
            "the test set again."
        )
    OUTPUT_DIR.mkdir(exist_ok=True)

    model_hash_before = file_sha256(MODEL_PATH)
    extractor_hash_before = file_sha256(EXTRACTOR_PATH)
    with OPTIMIZATION_RESULTS_PATH.open(encoding="utf-8") as source:
        optimization_results = json.load(source)
    model = joblib.load(MODEL_PATH)
    extractor = joblib.load(EXTRACTOR_PATH)
    validate_selected_artifacts(model, extractor, optimization_results)

    started = time.perf_counter()
    texts, truth = read_test_data()
    if set(truth) != set(LABEL_IDS):
        raise ValueError("Test split must contain all six expected emotion labels.")

    predictions = extractor.transform(texts)
    predictions = model.predict(predictions)
    evaluation_seconds = time.perf_counter() - started
    metrics = compute_metrics(truth, predictions)
    pairs = confusion_pairs(metrics["confusion_matrix"])
    write_error_examples(texts, truth, predictions, pairs)
    save_confusion_matrix(metrics["confusion_matrix"])

    selected = optimization_results["selected_model"]
    validation_metrics = {
        key: selected[key]
        for key in ("accuracy", "macro_f1", "balanced_accuracy", "per_class")
    }
    # Derive validation weighted F1 from saved class F1 and supports; no validation
    # inference is repeated.
    validation_support = [
        selected["per_class"][emotion]["support"] for emotion in EMOTIONS
    ]
    validation_total = sum(validation_support)
    validation_weighted_f1 = sum(
        selected["per_class"][emotion]["f1"] * validation_support[index]
        for index, emotion in enumerate(EMOTIONS)
    ) / validation_total
    validation_metrics["weighted_f1"] = float(validation_weighted_f1)

    gaps = {
        key: metrics[key] - validation_metrics[key]
        for key in ("accuracy", "macro_f1", "weighted_f1", "balanced_accuracy")
    }
    macro_gap = gaps["macro_f1"]
    if macro_gap >= 0:
        interpretation = (
            f"Test Macro F1 is {macro_gap * 100:.2f} percentage points higher than "
            "validation; there is no observed validation-to-test Macro-F1 drop."
        )
    elif macro_gap > -0.02:
        interpretation = (
            f"Test Macro F1 is {abs(macro_gap) * 100:.2f} percentage points below "
            "validation. This is a modest generalization gap and is not, by itself, "
            "strong evidence of overfitting."
        )
    else:
        interpretation = (
            f"Test Macro F1 is {abs(macro_gap) * 100:.2f} percentage points below "
            "validation. This is a notable generalization gap worth investigating; "
            "possible causes include split variation, source artifacts, or "
            "overfitting, but one test split cannot identify the cause."
        )

    model_hash_after = file_sha256(MODEL_PATH)
    extractor_hash_after = file_sha256(EXTRACTOR_PATH)
    if model_hash_before != model_hash_after or extractor_hash_before != extractor_hash_after:
        raise RuntimeError("Selected model or extractor artifact changed during evaluation.")

    result = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "test_file": "sampled/test.csv",
        "test_evaluation_passes": 1,
        "test_predictions_generated": 1,
        "test_rows": len(truth),
        "selected_model": {
            "feature": selected["feature"],
            "C": model.C,
            "class_weight": model.class_weight,
            "validation_macro_f1": selected["macro_f1"],
        },
        "artifact_integrity": {
            "model_sha256_before": model_hash_before,
            "model_sha256_after": model_hash_after,
            "model_unchanged": model_hash_before == model_hash_after,
            "extractor_sha256_before": extractor_hash_before,
            "extractor_sha256_after": extractor_hash_after,
            "extractor_unchanged": extractor_hash_before == extractor_hash_after,
        },
        "evaluation_seconds": evaluation_seconds,
        "validation_metrics": validation_metrics,
        "test_metrics": metrics,
        "generalization_gaps": gaps,
        "common_error_pairs": pairs,
        "generalization_interpretation": interpretation,
        "test_used_for_training_or_selection": False,
    }
    (OUTPUT_DIR / "test_metrics.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    write_report(result)

    print(
        f"Independent test evaluation complete: accuracy={metrics['accuracy']:.4f}, "
        f"macro_f1={metrics['macro_f1']:.4f}, "
        f"weighted_f1={metrics['weighted_f1']:.4f}, "
        f"balanced_accuracy={metrics['balanced_accuracy']:.4f}. "
        f"Test prediction passes: 1; evaluation time: {evaluation_seconds:.2f}s."
    )


if __name__ == "__main__":
    main()
