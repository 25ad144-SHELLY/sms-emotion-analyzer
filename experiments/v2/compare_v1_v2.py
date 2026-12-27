"""Evaluate frozen V1 and V2 models on the same V2 held-out messages."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ml.preprocessing.preprocess import clean_text, norm_key


OUTPUT_DIR = Path(__file__).resolve().parent / "comparison"
V1_SPLITS = ROOT / "ml" / "data" / "raw"
V1_MODEL_PATH = ROOT / "models" / "baseline_best.joblib"
V2_TEST_PATH = ROOT / "experiments" / "v2" / "sampled" / "test.csv"
V2_MODEL_PATH = (
    ROOT / "experiments" / "v2" / "optimization" / "selected_linear_svm.joblib"
)
V2_EXTRACTOR_PATH = (
    ROOT
    / "experiments"
    / "v2"
    / "optimization"
    / "selected_feature_extractor.joblib"
)
V2_TEST_METRICS_PATH = (
    ROOT / "experiments" / "v2" / "final_evaluation" / "test_metrics.json"
)
LABEL_IDS = ("0", "1", "2", "3", "4", "5")
EMOTIONS = ("sadness", "joy", "love", "anger", "fear", "surprise")
LABEL_NAMES = dict(zip(LABEL_IDS, EMOTIONS))
V1_RAW_SPLIT_FILES = ("training.csv", "validation.csv", "test.csv")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_test_rows() -> tuple[list[str], list[str], list[int]]:
    texts: list[str] = []
    labels: list[str] = []
    source_rows: list[int] = []
    with V2_TEST_PATH.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != ["text", "label"]:
            raise ValueError(f"Unexpected V2 test schema: {reader.fieldnames}")
        for line_number, row in enumerate(reader, start=2):
            text = row.get("text")
            label = row.get("label")
            if text is None or not text.strip():
                raise ValueError(f"Empty message in V2 test at line {line_number}")
            if label not in LABEL_NAMES:
                raise ValueError(f"Unknown label {label!r} at line {line_number}")
            texts.append(text)
            labels.append(label)
            source_rows.append(line_number)
    return texts, labels, source_rows


def load_v1_evaluation_keys() -> tuple[set[str], dict[str, int]]:
    keys: set[str] = set()
    split_counts: dict[str, int] = {}
    for filename in V1_RAW_SPLIT_FILES:
        path = V1_SPLITS / filename
        split_keys: set[str] = set()
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if not reader.fieldnames or not {"text", "label"}.issubset(
                reader.fieldnames
            ):
                raise ValueError(f"Unexpected V1 split schema: {path}")
            for row in reader:
                text = row.get("text") or ""
                if text.strip():
                    split_keys.add(norm_key(text))
        split_counts[filename] = len(split_keys)
        keys.update(split_keys)
    return keys, split_counts


def validate_v1_artifact(artifact: Any) -> tuple[Any, Any]:
    if not isinstance(artifact, dict) or not {
        "vectorizer",
        "classifier",
        "label_map",
    }.issubset(artifact):
        raise ValueError("V1 frozen artifact has an unexpected structure.")
    vectorizer = artifact["vectorizer"]
    classifier = artifact["classifier"]
    expected_map = {index: name for index, name in enumerate(EMOTIONS)}
    if artifact["label_map"] != expected_map:
        raise ValueError(f"Unexpected V1 label map: {artifact['label_map']}")
    if list(classifier.classes_) != list(range(len(EMOTIONS))):
        raise ValueError(f"Unexpected V1 classifier classes: {classifier.classes_}")
    if len(vectorizer.vocabulary_) != classifier.coef_.shape[1]:
        raise ValueError("V1 classifier feature count does not match its vectorizer.")
    return vectorizer, classifier


def validate_v2_artifacts(
    model: Any, extractor: Any, v2_evaluation: dict[str, Any]
) -> None:
    selected = v2_evaluation["selected_model"]
    if (
        selected["feature"] != "combined_word_1_2_char_3_5"
        or float(selected["C"]) != 1.0
    ):
        raise ValueError("Saved V2 evaluation does not describe the requested model.")
    if tuple(model.classes_) != tuple(LABEL_IDS):
        raise ValueError(f"Unexpected V2 model classes: {model.classes_}")
    if not hasattr(extractor, "transform"):
        raise TypeError("V2 feature extractor has no transform method.")


def calculate_metrics(
    truth: list[str], predictions: list[str]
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
        "balanced_accuracy": float(
            balanced_accuracy_score(truth, predictions)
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
            truth, predictions, labels=list(LABEL_IDS)
        ).tolist(),
    }


def write_confusion_matrices(
    v1_matrix: list[list[int]], v2_matrix: list[list[int]]
) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(14, 6.2))
    maximum = max(max(row) for row in v1_matrix + v2_matrix)
    for axis, matrix, title in (
        (axes[0], v1_matrix, "Frozen V1"),
        (axes[1], v2_matrix, "Frozen V2"),
    ):
        image = axis.imshow(matrix, cmap="Blues", vmin=0, vmax=maximum)
        axis.set(
            xticks=range(len(EMOTIONS)),
            yticks=range(len(EMOTIONS)),
            xticklabels=EMOTIONS,
            yticklabels=EMOTIONS,
            xlabel="Predicted emotion",
            ylabel="True emotion",
            title=f"{title} confusion matrix",
        )
        plt.setp(axis.get_xticklabels(), rotation=35, ha="right", rotation_mode="anchor")
        threshold = maximum / 2
        for row_index, row in enumerate(matrix):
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
    figure.colorbar(image, ax=axes, fraction=0.025, pad=0.03)
    figure.suptitle(
        "V1 vs V2 on the same eligible V2 held-out messages",
        fontsize=13,
        fontweight="bold",
    )
    figure.tight_layout()
    figure.savefig(OUTPUT_DIR / "comparative_confusion_matrix.png", dpi=160)
    plt.close(figure)

    with (OUTPUT_DIR / "comparative_confusion_matrices.csv").open(
        "w", encoding="utf-8", newline=""
    ) as output:
        writer = csv.writer(output)
        writer.writerow(["model", "true_emotion", *EMOTIONS])
        for model_name, matrix in (("V1", v1_matrix), ("V2", v2_matrix)):
            for emotion, row in zip(EMOTIONS, matrix):
                writer.writerow([model_name, emotion, *row])


def write_report(result: dict[str, Any]) -> None:
    v1 = result["metrics"]["V1"]
    v2 = result["metrics"]["V2"]
    gaps = result["v2_vs_v1"]
    lines = [
        "# EMOTIS V1 vs V2 — Fair Common-Set Comparison",
        "",
        f"Generated: {result['generated_at_utc']}",
        "",
        "## Comparison method and eligibility",
        "",
        "Both frozen models were evaluated on exactly the same eligible records: "
        "the V2 held-out test messages. V1 used its saved baseline vectorizer and "
        "classifier after applying its own `clean_text()` preprocessing once to "
        "each raw message. V2 used its saved combined word/character feature "
        "extractor directly on the raw messages, matching its training pipeline.",
        "",
        "V2 sample creation excluded normalized message matches from all V1 raw "
        "training, validation, and test splits. This audit rechecked that rule "
        "before evaluation. No model was retrained or tuned.",
        "",
        f"- V2 test rows read: {result['counts']['v2_test_rows_read']:,}",
        f"- Distinct normalized V2 test messages: "
        f"{result['counts']['distinct_v2_test_messages']:,}",
        f"- Eligible shared evaluation messages: "
        f"{result['counts']['shared_evaluation_messages']:,}",
        f"- Excluded due to overlap with any V1 raw split: "
        f"{result['counts'].get('excluded_v1_overlap', 0):,}",
        f"- Excluded due to duplicate normalized V2 test messages: "
        f"{result['counts'].get('excluded_duplicate', 0):,}",
        f"- Excluded due to empty text or unsupported label: "
        f"{result['counts'].get('excluded_invalid', 0):,}",
        "",
        "This is a shared common evaluation set for model comparison; it is the "
        "V2 test split, not the original V1 test split. It is independent of V1 "
        "train/validation/test records under the documented normalized-text "
        "matching rule.",
        "",
        "## Overall results on the same messages",
        "",
        "| Metric | V1 | V2 | V2 − V1 |",
        "|---|---:|---:|---:|",
    ]
    for key, label in (
        ("accuracy", "Accuracy"),
        ("macro_f1", "Macro F1"),
        ("weighted_f1", "Weighted F1"),
        ("balanced_accuracy", "Balanced Accuracy"),
    ):
        lines.append(
            f"| {label} | {v1[key]:.4f} | {v2[key]:.4f} | {gaps[key]:+.4f} |"
        )
    lines.extend(
        [
            "",
            "## Per-class metrics",
            "",
            "| Emotion | V1 precision | V1 recall | V1 F1 | V2 precision | V2 recall | V2 F1 | F1 difference | Support |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for emotion in EMOTIONS:
        v1_class = v1["per_class"][emotion]
        v2_class = v2["per_class"][emotion]
        lines.append(
            f"| {emotion} | {v1_class['precision']:.4f} | "
            f"{v1_class['recall']:.4f} | {v1_class['f1']:.4f} | "
            f"{v2_class['precision']:.4f} | {v2_class['recall']:.4f} | "
            f"{v2_class['f1']:.4f} | "
            f"{v2_class['f1'] - v1_class['f1']:+.4f} | {v1_class['support']:,} |"
        )
    lines.extend(
        [
            "",
            "## Confusion matrices",
            "",
            "The image shows both models on the identical messages; the CSV contains "
            "both sets of confusion counts.",
            "",
            "![Comparative V1 and V2 confusion matrices](./comparative_confusion_matrix.png)",
            "",
            "## Interpretation and limitations",
            "",
            "The shared-set scores provide a direct paired comparison of the frozen "
            "models on the same examples. Differences can reflect both model "
            "capability and preprocessing choices, because each system uses its "
            "own established preprocessing and feature extraction as required.",
            "",
            "The source is the same English Twitter emotion corpus, not an external "
            "SMS dataset. This comparison therefore measures within-corpus "
            "performance and cannot establish real-world SMS generalization. The "
            "V2 test data were previously used for V2's independent final test "
            "report, but not for training or tuning; this comparison reuses the "
            "frozen predictions on that same held-out set.",
            "",
            "Artifact hashes before and after evaluation are recorded in "
            "`comparison_metrics.json` to verify that original model files were "
            "preserved.",
        ]
    )
    (OUTPUT_DIR / "comparison_report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


def main() -> None:
    saved_metrics_path = OUTPUT_DIR / "comparison_metrics.json"
    saved_report_path = OUTPUT_DIR / "comparison_report.md"
    if saved_metrics_path.is_file() and not saved_report_path.exists():
        with saved_metrics_path.open(encoding="utf-8") as source:
            saved_result = json.load(source)
        if not saved_result.get("all_artifacts_unchanged"):
            raise ValueError("Saved comparison metrics do not confirm artifact integrity.")
        write_report(saved_result)
        print("Generated report from saved paired predictions; models were not reloaded.")
        return
    if OUTPUT_DIR.exists() and any(OUTPUT_DIR.iterdir()):
        raise FileExistsError(
            f"{OUTPUT_DIR} already contains comparison outputs; refusing to overwrite."
        )
    OUTPUT_DIR.mkdir(exist_ok=True)

    artifact_paths = (
        V1_MODEL_PATH,
        V2_MODEL_PATH,
        V2_EXTRACTOR_PATH,
    )
    hashes_before = {str(path.relative_to(ROOT)): sha256(path) for path in artifact_paths}
    with V2_TEST_METRICS_PATH.open(encoding="utf-8") as source:
        saved_v2_evaluation = json.load(source)

    v1_artifact = joblib.load(V1_MODEL_PATH)
    v1_vectorizer, v1_classifier = validate_v1_artifact(v1_artifact)
    v2_model = joblib.load(V2_MODEL_PATH)
    v2_extractor = joblib.load(V2_EXTRACTOR_PATH)
    validate_v2_artifacts(v2_model, v2_extractor, saved_v2_evaluation)

    texts, labels, source_rows = load_test_rows()
    v1_keys, v1_split_counts = load_v1_evaluation_keys()

    counts = Counter()
    counts["v2_test_rows_read"] = len(texts)
    seen_keys: set[str] = set()
    eligible_indexes: list[int] = []
    for index, (text, label) in enumerate(zip(texts, labels)):
        key = norm_key(text)
        if not text.strip() or label not in LABEL_NAMES:
            counts["excluded_invalid"] += 1
            continue
        if key in seen_keys:
            counts["excluded_duplicate"] += 1
            continue
        seen_keys.add(key)
        if key in v1_keys:
            counts["excluded_v1_overlap"] += 1
            continue
        eligible_indexes.append(index)
    counts["distinct_v2_test_messages"] = len(seen_keys)
    counts["shared_evaluation_messages"] = len(eligible_indexes)

    if not eligible_indexes:
        raise ValueError(
            "No common eligible evaluation messages remain after V1 overlap checks."
        )
    eligible_texts = [texts[index] for index in eligible_indexes]
    eligible_labels = [labels[index] for index in eligible_indexes]

    v1_cleaned = [clean_text(text)[0] for text in eligible_texts]
    v1_features = v1_vectorizer.transform(v1_cleaned)
    v1_predictions_raw = v1_classifier.predict(v1_features)
    v1_predictions = [
        str(int(label)) for label in v1_predictions_raw
    ]

    v2_features = v2_extractor.transform(eligible_texts)
    v2_predictions_raw = v2_model.predict(v2_features)
    v2_predictions = [str(label) for label in v2_predictions_raw]

    metrics = {
        "V1": calculate_metrics(eligible_labels, v1_predictions),
        "V2": calculate_metrics(eligible_labels, v2_predictions),
    }
    predictions_path = OUTPUT_DIR / "shared_predictions.csv"
    with predictions_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(
            ["source_test_row", "true_label", "true_emotion", "v1_prediction", "v2_prediction", "text"]
        )
        for index, true_label, v1_prediction, v2_prediction in zip(
            eligible_indexes, eligible_labels, v1_predictions, v2_predictions
        ):
            writer.writerow(
                [
                    source_rows[index],
                    true_label,
                    LABEL_NAMES[true_label],
                    v1_prediction,
                    v2_prediction,
                    texts[index],
                ]
            )

    write_confusion_matrices(
        metrics["V1"]["confusion_matrix"], metrics["V2"]["confusion_matrix"]
    )
    hashes_after = {str(path.relative_to(ROOT)): sha256(path) for path in artifact_paths}
    if hashes_before != hashes_after:
        raise RuntimeError("One or more frozen model artifacts changed during evaluation.")

    v2_prior_test = saved_v2_evaluation["test_metrics"]
    v2_eval_reproduction = {
        metric: {
            "prior_phase4": v2_prior_test[metric],
            "common_set_comparison": metrics["V2"][metric],
            "matches_prior_phase4": abs(
                v2_prior_test[metric] - metrics["V2"][metric]
            )
            < 1e-12,
        }
        for metric in ("accuracy", "macro_f1", "weighted_f1", "balanced_accuracy")
    }
    result = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "evaluation_set": "V2 sampled/test.csv after eligibility exclusions",
        "v1_preprocessing": (
            "ml.preprocessing.preprocess.clean_text applied once to raw text; "
            "saved V1 TF-IDF vectorizer and classifier."
        ),
        "v2_preprocessing": (
            "Raw text passed to saved combined word (1,2) and char (3,5) "
            "TF-IDF FeatureUnion; saved V2 LinearSVC C=1.0."
        ),
        "counts": dict(counts),
        "v1_raw_split_distinct_normalized_text_counts": v1_split_counts,
        "v1_raw_split_normalized_key_union": len(v1_keys),
        "metrics": metrics,
        "v2_vs_v1": {
            metric: metrics["V2"][metric] - metrics["V1"][metric]
            for metric in ("accuracy", "macro_f1", "weighted_f1", "balanced_accuracy")
        },
        "v2_common_comparison_vs_phase4": v2_eval_reproduction,
        "frozen_artifact_sha256_before": hashes_before,
        "frozen_artifact_sha256_after": hashes_after,
        "all_artifacts_unchanged": hashes_before == hashes_after,
        "models_retrained": False,
        "models_tuned": False,
    }
    (OUTPUT_DIR / "comparison_metrics.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    write_report(result)
    print(
        f"Compared frozen V1 and V2 on {counts['shared_evaluation_messages']:,} "
        "common eligible messages. "
        f"V1 Macro F1={metrics['V1']['macro_f1']:.4f}; "
        f"V2 Macro F1={metrics['V2']['macro_f1']:.4f}. "
        f"Excluded V1 overlaps={counts.get('excluded_v1_overlap', 0):,}; "
        f"duplicate messages={counts.get('excluded_duplicate', 0):,}."
    )


if __name__ == "__main__":
    main()
