# EMOTIS V2 Baseline Validation Report

Generated: 2026-12-26T08:34:46.821092+00:00

## Evaluation protocol

- TF-IDF is fitted on V2 training text only; the validation split is transformed.
- The test split was not loaded, evaluated, or used for selection.
- Word unigrams and bigrams use sparse CSR matrices and float32 TF-IDF values.
- Linear SVM and Logistic Regression use balanced class weights; Multinomial Naive Bayes receives balanced sample weights.
- The validation winner is selected by Macro F1, then Balanced Accuracy.
- This is baseline comparison only; no hyperparameter tuning was performed.

Training rows: 80,000
Validation rows: 10,000
Vocabulary features: 116,730
Combined sparse matrix size: 19.5 MiB
TF-IDF build time: 4.12 s
Total runtime: 28.85 s
Validation-selected model: **linear_svm_balanced**

## Validation comparison

| Model | Accuracy | Macro F1 | Weighted F1 | Balanced Accuracy | Fit seconds |
|---|---:|---:|---:|---:|---:|
| linear_svm_balanced | 0.9698 | 0.9616 | 0.9698 | 0.9648 | 4.19 |
| logistic_regression_balanced | 0.9586 | 0.9514 | 0.9588 | 0.9638 | 17.72 |
| multinomial_nb_balanced | 0.9004 | 0.8601 | 0.9041 | 0.9181 | 0.06 |

## Per-class validation metrics

### linear_svm_balanced

| Emotion | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| sadness | 0.9797 | 0.9728 | 0.9762 | 3,124 |
| joy | 0.9770 | 0.9759 | 0.9764 | 3,482 |
| love | 0.9349 | 0.9833 | 0.9585 | 657 |
| anger | 0.9594 | 0.9567 | 0.9581 | 1,409 |
| fear | 0.9613 | 0.9568 | 0.9590 | 1,064 |
| surprise | 0.9396 | 0.9432 | 0.9414 | 264 |
Confusion matrix: `linear_svm_balanced_validation_confusion.png` (counts also saved as `linear_svm_balanced_validation_confusion.csv`).

### logistic_regression_balanced

| Emotion | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| sadness | 0.9749 | 0.9565 | 0.9656 | 3,124 |
| joy | 0.9737 | 0.9563 | 0.9649 | 3,482 |
| love | 0.8868 | 0.9893 | 0.9353 | 657 |
| anger | 0.9464 | 0.9532 | 0.9498 | 1,409 |
| fear | 0.9392 | 0.9577 | 0.9483 | 1,064 |
| surprise | 0.9209 | 0.9697 | 0.9446 | 264 |
Confusion matrix: `logistic_regression_balanced_validation_confusion.png` (counts also saved as `logistic_regression_balanced_validation_confusion.csv`).

### multinomial_nb_balanced

| Emotion | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| sadness | 0.9687 | 0.8921 | 0.9288 | 3,124 |
| joy | 0.9562 | 0.8840 | 0.9187 | 3,482 |
| love | 0.6632 | 0.9589 | 0.7841 | 657 |
| anger | 0.9089 | 0.9063 | 0.9076 | 1,409 |
| fear | 0.8746 | 0.9239 | 0.8985 | 1,064 |
| surprise | 0.5859 | 0.9432 | 0.7228 | 264 |
Confusion matrix: `multinomial_nb_balanced_validation_confusion.png` (counts also saved as `multinomial_nb_balanced_validation_confusion.csv`).

## Memory

Sampled process working set at recorded phase checkpoints: 137.4–251.9 MiB. This is checkpoint sampling rather than a continuously measured peak. CSR matrix buffer size is reported separately above.

## Artifacts

- `validation_metrics.json`: complete scalar, per-class, timing, memory, and confusion-matrix metrics.
- `tfidf_vectorizer.joblib` and one `.joblib` classifier per model.
- One validation confusion-matrix PNG and CSV per model.

No V2 test metrics are reported. Do not compare test performance until the model and configuration are frozen.
