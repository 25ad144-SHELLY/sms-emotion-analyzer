"""Run all Phase 3 diagnostics and write the report. Never touches the test set.

Usage: python ml/evaluation/run_phase3.py   (then ml/evaluation/verify_phase3.py)
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.evaluation.data_access import install_test_lock, load_split, opened_repo_files  # noqa: E402

install_test_lock()  # before anything else can open a file

import joblib  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ml.evaluation.behaviour_tests import run_cases  # noqa: E402
from ml.evaluation.cross_validation import cross_validate  # noqa: E402
from ml.evaluation.error_analysis import analyse  # noqa: E402
from ml.evaluation.metrics import EMOTION_ORDER, compute_split_metrics  # noqa: E402
from ml.explainability.explain import explain, global_top_terms, verify_additivity  # noqa: E402

REPORTS = REPO_ROOT / "reports"
FIGURES = REPORTS / "figures"
MODEL_FILES = {"linearsvm": "baseline_best.joblib", "logreg": "tfidf_logreg.joblib", "mnb": "tfidf_mnb.joblib"}
MODEL_NAMES = {"linearsvm": "Linear SVM (selected)", "logreg": "Logistic Regression", "mnb": "Multinomial NB"}
BLUE, PALE, INK, MUTED = "#2a78d6", "#9ec5f4", "#0b0b0b", "#52514e"


def style(ax: Any, title: str) -> None:
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold", color=INK)
    ax.tick_params(length=0, colors=MUTED)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#c3c2b7")


def save(fig: Any, name: str) -> None:
    fig.savefig(FIGURES / name, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def make_figures(errors: dict, cv: dict, top_terms: dict) -> list[str]:
    names = ["12_validation_confusion_pairs.png", "13_validation_error_by_margin.png",
             "14_cv_per_class_f1.png", "15_top_terms_per_emotion.png"]

    pairs = errors["confusion_pairs"][:10][::-1]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    bars = ax.barh([f"{p['true']} → {p['predicted']}" for p in pairs], [p["count"] for p in pairs], color=BLUE, height=.6)
    ax.bar_label(bars, padding=4, color=INK, fontsize=9)
    ax.set_xticks([])
    style(ax, "Ten most common validation errors (true → predicted)")
    save(fig, names[0])

    bands = errors["margins"]["by_margin"]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    bars = ax.bar(list(bands), [b["error_rate"] * 100 for b in bands.values()], color=BLUE, width=.6)
    ax.bar_label(bars, labels=[f"{b['error_rate']:.0%}\n{b['errors']} of {b['rows']}" for b in bands.values()],
                 padding=3, color=INK, fontsize=9)
    ax.set_yticks([])
    ax.set_ylim(0, max(b["error_rate"] for b in bands.values()) * 125)
    ax.set_xlabel("SVM margin (top score minus second score; not a probability)", color=MUTED)
    style(ax, "Validation error rate by SVM margin")
    save(fig, names[1])

    fig, ax = plt.subplots(figsize=(8, 4.2))
    mean = cv["models"]["linearsvm"]["per_class_f1_mean"]
    for i, e in enumerate(EMOTION_ORDER):
        vals = [f["linearsvm"]["per_class_f1"][e] for f in cv["folds"]]
        ax.scatter([i] * len(vals), vals, s=48, color=PALE, edgecolor="white", linewidth=1, zorder=2,
                   label="Single fold" if i == 0 else None)
        ax.scatter([i], [mean[e]], s=90, marker="D", color=BLUE, edgecolor="white", linewidth=1, zorder=3,
                   label="Mean of 5 folds" if i == 0 else None)
        ax.annotate(f"{mean[e]:.3f}", (i, mean[e]), xytext=(11, -3), textcoords="offset points", fontsize=9, color=INK)
    ax.set_xticks(range(len(EMOTION_ORDER)), EMOTION_ORDER)
    ax.set_xlim(-.5, len(EMOTION_ORDER) - .3)
    ax.set_ylabel("Out-of-fold F1", color=MUTED)
    ax.grid(axis="y", color="#e1e0d9", linewidth=.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="lower left", fontsize=9)
    style(ax, "Linear SVM: F1 per emotion across five training folds (axis is zoomed)")
    save(fig, names[2])

    fig, axes = plt.subplots(2, 3, figsize=(12, 7.4), sharex=True)
    for ax, e in zip(axes.ravel(), EMOTION_ORDER):
        terms = top_terms[e][:10][::-1]
        bars = ax.barh([t["term"] for t in terms], [t["coefficient"] for t in terms], color=BLUE, height=.6)
        ax.bar_label(bars, fmt="%.1f", padding=3, fontsize=8, color=INK)
        ax.set_xticks([])
        style(ax, e)
    fig.suptitle("Terms with the largest positive SVM coefficient per emotion", x=.01, ha="left", fontweight="bold")
    fig.tight_layout()
    save(fig, names[3])
    return [f"reports/figures/{n}" for n in names]


def md_table(head: list[str], rows: list[list[Any]]) -> list[str]:
    esc = lambda v: str(v).replace("|", "\\|")  # noqa: E731
    return ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head),
            *("| " + " | ".join(esc(c) for c in r) + " |" for r in rows), ""]


def rate_rows(groups: dict[str, dict]) -> list[list[Any]]:
    return [[k, g["rows"], g["errors"], "n/a" if g["error_rate"] is None else f"{g['error_rate']:.1%}"]
            for k, g in groups.items()]


def write_markdown(r: dict[str, Any]) -> None:
    e, cv, b, a = r["error_analysis"], r["cross_validation"], r["behaviour_tests"], r["explainability"]["additivity"]
    n, v, m, g, ln = e["negation"], e["unknown_vocabulary"], e["margins"], e["model_agreement"], e["label_noise"]
    head = ["Group", "Rows", "Errors", "Error rate"]
    L = [
        "# EMOTIS — Phase 3: Error Analysis and Explainability", "",
        f"> Generated: `{r['generated_at_utc']}`  ",
        "> Diagnostic only: no model was tuned, replaced or saved, and the test set was not opened.", "",
        "## 1. Validation errors", "",
        f"The frozen Linear SVM makes **{e['errors']} errors in {e['rows']:,} rows** "
        f"(accuracy {r['validation_metrics']['accuracy']:.4f}, Macro F1 {r['validation_metrics']['macro_f1']:.4f}, "
        "identical to Phase 2).", "",
        "### Confusion pairs", "",
        *md_table(["True", "Predicted", "Count", "Share of errors", "Share of true class"],
                  [[p["true"], p["predicted"], p["count"], f"{p['share_of_errors']:.1%}", f"{p['share_of_true_class']:.1%}"]
                   for p in e["confusion_pairs"][:10]]),
        "![Confusion pairs](figures/12_validation_confusion_pairs.png)", "",
        "### Negation", "",
        f"- Negation words in the model's vocabulary: **{len(n['negation_words_in_model_vocabulary'])} of "
        f"{len(n['negation_words'])}**.",
        f"- Deleting every negation word leaves the model input unchanged in "
        f"**{n['rows_unchanged_when_negation_deleted']} of {n['rows_with_negation']['rows']}** rows that contain one.",
        f"- \"Deciding word\" is the term contributing most to the prediction; it counts as negated if a negation "
        f"word appears in the {n['window_words']} words before it.", "",
        *md_table(head, rate_rows({"Contains negation": n["rows_with_negation"], "No negation": n["rows_without_negation"],
                                   "Deciding word negated": n["deciding_word_negated"],
                                   "Deciding word not negated": n["deciding_word_not_negated"]})),
        "### Unknown vocabulary", "",
        f"{v['unknown_tokens']:,} of {v['content_tokens']:,} content words ({v['unknown_token_rate']:.1%}) are unknown to the "
        f"model; {v['rows_with_no_known_features']} row(s) have no known feature at all.", "",
        *md_table(["Share of unknown words", *head[1:]], rate_rows(v["by_unknown_share"])),
        "### Low-margin predictions", "",
        f"{m['note']} Rows below {m['low_margin_threshold']} are {m['low_margin']['rows'] / e['rows']:.1%} of validation "
        f"and hold {m['low_margin']['share_of_all_errors']:.1%} of errors.", "",
        *md_table(["Margin", *head[1:]], rate_rows(m["by_margin"])),
        "![Error by margin](figures/13_validation_error_by_margin.png)", "",
        "### Model agreement", "",
        *md_table(head, rate_rows({"All three models agree": g["all_three_agree"],
                                   "At least one disagrees": g["at_least_one_disagrees"]})),
        f"All three models are wrong on {g['models_correct_counts']['0']} rows, giving the same wrong answer on "
        f"{g['all_wrong_same_answer']}. Another model is right on {g['svm_wrong_but_another_correct']} SVM errors.", "",
        "### Message length", "", *md_table(head, rate_rows(e["length"])),
        "### Potential label noise", "",
        f"**{ln['candidates']} candidates** ({ln['rule']}). {ln['note']} "
        "See `phase3_label_review_candidates.csv`.", "",
        "## 2. Five-fold cross-validation (training data only)", "",
        f"{cv['rows']:,} rows, stratified, seed {cv['seed']}. Vocabulary, IDF, class weights and classifier were re-fitted "
        "in every fold using the frozen Phase 2 settings.", "",
        *md_table(["Model", "Macro F1 (mean ± SD)", "Accuracy (mean ± SD)"],
                  [[MODEL_NAMES[k], f"{x['macro_f1_mean']:.4f} ± {x['macro_f1_std']:.4f}",
                    f"{x['accuracy_mean']:.4f} ± {x['accuracy_std']:.4f}"] for k, x in cv["models"].items()]),
        *md_table(["Fold", "Fit rows", "Held-out rows", "Vocabulary", "SVM Macro F1", "SVM Macro F1 on its own fit rows"],
                  [[f["fold"], f["fit_rows"], f["held_out_rows"], f["vocab_size"], f"{f['linearsvm']['macro_f1']:.4f}",
                    f"{f['fit_macro_f1']:.4f}"] for f in cv["folds"]]),
        "SVM minus Logistic Regression, Macro F1 by fold: "
        + ", ".join(f"{d:+.4f}" for d in cv["svm_minus_logreg_macro_f1_by_fold"]) + ".", "",
        *md_table(["Emotion", "SVM F1 (mean ± SD)"],
                  [[k, f"{x:.4f} ± {cv['models']['linearsvm']['per_class_f1_std'][k]:.4f}"]
                   for k, x in cv["models"]["linearsvm"]["per_class_f1_mean"].items()]),
        "![CV per class](figures/14_cv_per_class_f1.png)", "",
        f"Out-of-fold SVM errors: {cv['svm_out_of_fold']['errors']:,}. Most common: "
        + ", ".join(f"{p['true']} → {p['predicted']} ({p['count']})" for p in cv["svm_out_of_fold"]["confusion_pairs"][:5])
        + f". Label-review candidates in training data: {cv['label_review_candidates']} "
          "(flagged in `phase3_cv_oof_predictions.csv`).", "",
        "## 3. Explainability", "",
        "Score = intercept + Σ (TF-IDF value × coefficient). This is exact for a linear model.", "",
        f"- Checked {a['scores_checked']:,} scores across {a['messages']:,} validation messages.",
        f"- Largest difference from the SVM's own decision score: **{a['max_abs_difference']:.1e}**.",
        f"- Prediction mismatches: **{a['prediction_mismatches']}**.", "",
        "![Top terms](figures/15_top_terms_per_emotion.png)", "",
    ]
    for x in r["explainability"]["examples"]:
        w = x["predicted"]
        L += [f"**\"{x['input']}\"** → {w} (runner-up {x['runner_up']}, margin {x['margin']:.2f})", "",
              *md_table(["Part", f"Contribution to {w}"],
                        [["intercept", f"{x['intercepts'][w]:+.4f}"],
                         *[[t["term"], f"{t['contribution'][w]:+.4f}"] for t in x["terms"]],
                         ["**score**", f"**{x['scores'][w]:+.4f}**"]])]
    L += ["## 4. Behaviour tests", "",
          "**These are handwritten probes, not a representative performance benchmark.** Neutral and unknown-vocabulary "
          "cases have no correct answer among the six emotions, so they pass if the margin is low "
          f"(below {m['low_margin_threshold']}).", "",
          *md_table(["Category", "Passed"], [[k, f"{x['passed']} / {x['total']}"] for k, x in b["by_category"].items()]),
          *md_table(["Category", "Message", "Expected", "Predicted", "Margin", "Terms the model saw", "Result"],
                    [[c["category"], c["text"], c["expected"], c["predicted"], f"{c['margin']:.2f}",
                      ", ".join(c["terms_seen"]) or "(none)", "pass" if c["passed"] else "**fail**"] for c in b["cases"]]),
          "## 5. Limits", "",
          "- Validation was already used to choose among the Phase 2 candidates, so validation figures are slightly optimistic.",
          "- Nearly all rows contain \"feel\" or \"feeling\"; results may not carry over to everyday SMS.",
          "- Coefficients show what the model uses, not what causes an emotion.", ""]
    (REPORTS / "phase3_report.md").write_text("\n".join(L), encoding="utf-8")


def main() -> None:
    models = {}
    for name, file in MODEL_FILES.items():
        art = joblib.load(REPO_ROOT / "models" / file)
        models[name] = (art["vectorizer"], art["classifier"])
    vec, clf = models["linearsvm"]
    val_x, val_y = load_split("validation")
    train_x, train_y = load_split("train")

    summary, errors, review = analyse(val_x, val_y, models)
    print(f"[errors] {summary['errors']} of {summary['rows']}")
    cv, oof = cross_validate(train_x, train_y, models)
    print(f"[cv] SVM macro F1 {cv['models']['linearsvm']['macro_f1_mean']:.4f}")
    top_terms = global_top_terms(vec, clf)
    report = {
        "project": "EMOTIS — SMS Emotion Analyzer",
        "phase": "Phase 3 — Error Analysis and Explainability",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "test_set_opened": False,
        "validation_metrics": compute_split_metrics(val_y, clf.predict(vec.transform(val_x))),
        "error_analysis": summary,
        "cross_validation": cv,
        "explainability": {
            "additivity": verify_additivity(val_x, vec, clf),
            "top_terms": top_terms,
            "examples": [explain(t, vec, clf, raw_sms=True) for t in
                         ("I'm happy", "I'm not happy", "I feel nervous but excited about tomorrow")],
        },
        "behaviour_tests": run_cases(vec, clf),
    }
    errors.to_csv(REPORTS / "phase3_validation_errors.csv", index=False, encoding="utf-8")
    review.to_csv(REPORTS / "phase3_label_review_candidates.csv", index=False, encoding="utf-8")
    oof.to_csv(REPORTS / "phase3_cv_oof_predictions.csv", index=False, encoding="utf-8")
    report["figures"] = make_figures(summary, cv, top_terms)
    write_markdown(report)
    report["repo_files_opened"] = opened_repo_files()
    (REPORTS / "phase3_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[done] reports/phase3_report.md")


if __name__ == "__main__":
    main()
