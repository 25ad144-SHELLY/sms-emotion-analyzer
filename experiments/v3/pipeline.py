"""Train, evaluate and release the seven-emotion V3 model. Every step first checks the dataset against PROTOCOL.md.

  python experiments/v3/pipeline.py build BATCH [BATCH ...] --source ID   joins all finished batches into one dataset
  python experiments/v3/pipeline.py check
  python experiments/v3/pipeline.py train      fits on train, chooses settings and the threshold on validation
  python experiments/v3/pipeline.py evaluate   uses the test split, once
  python experiments/v3/pipeline.py release    copies the evaluated model to models/v3 and prints its SHA-256
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.pipeline import FeatureUnion
from sklearn.svm import LinearSVC

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app.model_v2 import WordAndCharacterModel, tidy  # noqa: E402
from experiments.v3 import dataset  # noqa: E402
from experiments.v3.labels import EMOTION_ORDER, LABEL_TO_ID  # noqa: E402

RUN = Path(__file__).parent / "run"
RELEASED = ROOT / "models" / "v3"
FILES = ("feature_extractor.joblib", "linear_svm.joblib")
SEED = 42
C_VALUES = (0.1, 0.3, 1.0, 3.0)
MIN_DF = (1, 2)
MAX_ERROR = 0.03  # the Phase 4 target for answers called confident
IDS = list(range(len(EMOTION_ORDER)))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def part(rows: list[dataset.Row], split: str) -> tuple[list[str], np.ndarray]:
    """Messages as the backend will read them, and their label ids."""
    chosen = [r for r in rows if r["split"] == split]
    return [tidy(r["message"]) for r in chosen], np.array([LABEL_TO_ID[r["final_label"]] for r in chosen])


def fit_extractor(texts: list[str], min_df: int) -> FeatureUnion:
    """The V2 features, learned from the training messages only."""
    shared = {"min_df": min_df, "sublinear_tf": True, "dtype": np.float32}
    chars = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), **shared).fit(texts)
    # SMS has sequences such as "!!!" and "...". They belong to no word, so the backend could not explain their effect.
    in_words = sorted(c for c in chars.vocabulary_ if re.search(r"\w", c))
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), **shared)),
        ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), vocabulary=in_words, sublinear_tf=True, dtype=np.float32)),
    ]).fit(texts)


def measure(truth: np.ndarray, predicted: np.ndarray) -> dict[str, Any]:
    precision, recall, f1, support = precision_recall_fscore_support(truth, predicted, labels=IDS, zero_division=0)
    return {
        "messages": len(truth),
        "accuracy": float(accuracy_score(truth, predicted)),
        "macro_f1": float(f1_score(truth, predicted, labels=IDS, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(truth, predicted, labels=IDS, average="weighted", zero_division=0)),
        "per_emotion": {e: {"precision": float(precision[i]), "recall": float(recall[i]), "f1": float(f1[i]),
                            "support": int(support[i])} for i, e in enumerate(EMOTION_ORDER)},
        "confusion_matrix": confusion_matrix(truth, predicted, labels=IDS).tolist(),
    }


def margins(scores: np.ndarray) -> np.ndarray:
    top = np.sort(scores, axis=1)
    return top[:, -1] - top[:, -2]


def choose_threshold(margin: np.ndarray, correct: np.ndarray) -> float:
    """The lowest margin from which at most MAX_ERROR of the answers are wrong."""
    order = np.argsort(-margin, kind="stable")
    error = np.cumsum(~correct[order]) / np.arange(1, len(order) + 1)
    # Answers with the same margin are kept or refused together.
    last = np.append(np.diff(margin[order]) != 0, True)
    good = np.flatnonzero((error <= MAX_ERROR) & last)
    if not len(good):
        raise SystemExit(f"No threshold keeps errors within {MAX_ERROR:.0%} on validation, so this model cannot be used.")
    return float(margin[order][good[-1]])


def confident(margin: np.ndarray, correct: np.ndarray, threshold: float) -> dict[str, float | None]:
    kept = margin >= threshold
    return {"share": float(kept.mean()), "error": float((~correct[kept]).mean()) if kept.any() else None}


def train(rows: list[dataset.Row], run: Path = RUN) -> dict[str, Any]:
    if run.exists():
        raise SystemExit(f"{run} already exists. Move it away first; this script replaces no results.")
    texts, y = part(rows, "train")
    val_texts, val_y = part(rows, "validation")
    tried, best = [], None
    for min_df in MIN_DF:
        extractor = fit_extractor(texts, min_df)
        x, val_x = extractor.transform(texts), extractor.transform(val_texts)
        for c in C_VALUES:
            model = LinearSVC(C=c, class_weight="balanced", max_iter=10_000, random_state=SEED).fit(x, y)
            scores = model.decision_function(val_x)
            metrics = measure(val_y, scores.argmax(axis=1))
            tried.append({"min_df": min_df, "C": c, "macro_f1": metrics["macro_f1"]})
            if best is None or metrics["macro_f1"] > best[0]["macro_f1"]:
                best = (metrics, extractor, model, scores, tried[-1])
    metrics, extractor, model, scores, chosen = best
    margin, correct = margins(scores), scores.argmax(axis=1) == val_y
    threshold = choose_threshold(margin, correct)
    WordAndCharacterModel(extractor, model, "Linear SVM v3", EMOTION_ORDER)  # refuses what the backend could not use
    run.mkdir(parents=True)
    for name, value in zip(FILES, (extractor, model), strict=True):
        joblib.dump(value, run / name, compress=3)
    report = {
        "dataset_sha256": digest(dataset.DATA / "dataset.csv") if (dataset.DATA / "dataset.csv").is_file() else None,
        "counts": dataset.split_counts(rows), "seed": SEED, "scikit_learn": sklearn.__version__,
        "chosen": chosen, "tried": tried, "threshold": threshold,
        "validation": metrics | {"confident": confident(margin, correct, threshold)},
        "sha256": {name: digest(run / name) for name in FILES},
    }
    save_json(run / "training.json", report)
    return report


def load(run: Path) -> tuple[dict[str, Any], Any, Any]:
    """The candidate, only if its files are still the ones that were trained."""
    if not (run / "training.json").is_file():
        raise SystemExit("Nothing has been trained yet.")
    report = json.loads((run / "training.json").read_text(encoding="utf-8"))
    if any(digest(run / name) != sha256 for name, sha256 in report["sha256"].items()):
        raise SystemExit("The model files changed after training.")
    return report, *(joblib.load(run / name) for name in FILES)


def evaluate(rows: list[dataset.Row], run: Path = RUN) -> dict[str, Any]:
    if (run / "test.json").exists():
        raise SystemExit("The test split has already been used for this model. A second look would no longer be a test.")
    report, extractor, model = load(run)
    if report["counts"] != dataset.split_counts(rows):
        raise SystemExit("The dataset changed after training.")
    texts, y = part(rows, "test")
    scores = model.decision_function(extractor.transform(texts))
    correct = scores.argmax(axis=1) == y
    result = measure(y, scores.argmax(axis=1)) | {
        "confident": confident(margins(scores), correct, report["threshold"]), "sha256": report["sha256"]}
    save_json(run / "test.json", result)
    (run / "report.md").write_text(describe(report, result), encoding="utf-8")
    return result


def describe(report: dict[str, Any], test: dict[str, Any]) -> str:
    head = " | ".join(EMOTION_ORDER)
    few = [e for e, m in test["per_emotion"].items() if m["support"] < 100]
    counts = sorted(report["counts"]["train"].values())
    lines = [
        "# EMOTIS V3 evaluation", "",
        "The settings and the threshold were chosen on validation. The test split was used once, afterwards.", "",
        "| | Validation | Test |", "|---|---:|---:|",
        *(f"| {title} | {report['validation'][k]:.4f} | {test[k]:.4f} |" for title, k in
          (("Macro F1", "macro_f1"), ("Weighted F1", "weighted_f1"), ("Accuracy", "accuracy"))),
        "", "| Emotion (test) | Precision | Recall | F1 | Support |", "|---|---:|---:|---:|---:|",
        *(f"| {e} | {m['precision']:.4f} | {m['recall']:.4f} | {m['f1']:.4f} | {m['support']} |" for e, m in test["per_emotion"].items()),
        "", "Confusion matrix (test), true emotions in rows and predicted ones in columns:", "",
        f"| | {head} |", "|---|" + "---:|" * len(EMOTION_ORDER),
        *(f"| {e} | {' | '.join(map(str, row))} |" for e, row in zip(EMOTION_ORDER, test["confusion_matrix"], strict=True)),
        "", "## Limits", "",
        f"- Class imbalance: the largest emotion has {counts[-1] / max(1, counts[0]):.1f} times the training messages of the smallest.",
        f"- Fewer than 100 test messages, so the scores are rough: {', '.join(few) or 'none'}.",
        f"- Answers with a margin of at least {report['threshold']:.4f} are called confident.", "",
    ]
    return "\n".join(lines)


def release(run: Path = RUN, target: Path = RELEASED) -> str:
    """Copy the evaluated model, and return what to put in backend/app/config.py."""
    if not (run / "test.json").is_file():
        raise SystemExit("Evaluate the model before releasing it.")
    report, *_ = load(run)
    if json.loads((run / "test.json").read_text(encoding="utf-8"))["sha256"] != report["sha256"]:
        raise SystemExit("The evaluated model is not this one.")
    if target.exists():
        raise SystemExit(f"{target} already exists. Move it away first.")
    target.mkdir(parents=True)
    for name in FILES:
        shutil.copy2(run / name, target / name)
        if digest(target / name) != report["sha256"][name]:
            raise SystemExit(f"{name} was not copied correctly.")
    files = ",\n           ".join(f'"v3/{name}": "{report["sha256"][name]}"' for name in FILES)
    return f'MODELS:\n    "v3": {{{files}}},\nMARGIN_THRESHOLDS:\n    "v3": {report["threshold"]!r}'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build")
    b.add_argument("batches", type=Path, nargs="+", metavar="BATCH",
                   help="folder with sheet_annotator_1.csv, sheet_annotator_2.csv, groups.csv and adjudication.csv")
    b.add_argument("--source", required=True, help="the id of the source in provenance.json")
    for name in ("check", "train", "evaluate", "release"):
        commands.add_parser(name)
    args = parser.parse_args()
    try:
        if args.command == "build":
            files = [dataset.DATA / name for name in ("dataset.csv", "adjudication.csv")]
            for path in files:
                if path.exists():
                    raise SystemExit(f"{path} already exists. Move it away first; this script replaces no annotations.")
            built, log = dataset.build(args.batches, args.source)
            dataset.write(files[0], [*dataset.COLUMNS, dataset.GROUP, dataset.CORPUS_ID], built)
            dataset.write(files[1], dataset.ADJUDICATION_COLUMNS, log)
        rows = dataset.check()
    except dataset.DatasetError as exc:
        shown = exc.problems[:25]
        more = f"\n- and {len(exc.problems) - 25} more" if len(exc.problems) > 25 else ""
        raise SystemExit("The dataset does not satisfy the protocol, so nothing was trained:\n"
                         + "\n".join(f"- {p}" for p in shown) + more) from None
    print(json.dumps(dataset.split_counts(rows), indent=2))
    if args.command == "train":
        print(json.dumps(train(rows)["validation"], indent=2))
    elif args.command == "evaluate":
        print(json.dumps(evaluate(rows), indent=2))
    elif args.command == "release":
        print(f"Put these values in backend/app/config.py:\n{release()}")


if __name__ == "__main__":
    main()
