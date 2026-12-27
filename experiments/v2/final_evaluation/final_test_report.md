# EMOTIS V2 Phase 4: Independent Test Evaluation

Evaluated: 2026-12-26T09:08:58.385555+00:00

## Evaluation protocol

- Loaded the frozen selected V2 Linear SVM and saved combined feature extractor.
- Evaluated the held-out test split in one prediction pass.
- Did not fit, retrain, tune, or select using test data.
- The test split was read once; model predictions were generated once.
- Model and extractor SHA-256 values were checked before and after evaluation.

Selected model: `combined_word_1_2_char_3_5`, Linear SVM C=1.0, class_weight=balanced.
Test rows: 10,000

## Overall performance

| Metric | Validation | Independent test | Test − validation |
|---|---:|---:|---:|
| Accuracy | 0.9698 | 0.9701 | +0.0003 |
| Macro F1 | 0.9635 | 0.9639 | +0.0004 |
| Weighted F1 | 0.9698 | 0.9701 | +0.0003 |
| Balanced Accuracy | 0.9649 | 0.9676 | +0.0026 |

## Per-class results

| Emotion | Test precision | Test recall | Test F1 | Support | Validation F1 | F1 gap |
|---|---:|---:|---:|---:|---:|---:|
| sadness | 0.9771 | 0.9686 | 0.9728 | 3,124 | 0.9747 | -0.0019 |
| joy | 0.9782 | 0.9776 | 0.9779 | 3,482 | 0.9758 | +0.0020 |
| love | 0.9471 | 0.9817 | 0.9641 | 656 | 0.9581 | +0.0059 |
| anger | 0.9589 | 0.9596 | 0.9592 | 1,410 | 0.9608 | -0.0016 |
| fear | 0.9605 | 0.9596 | 0.9600 | 1,064 | 0.9590 | +0.0010 |
| surprise | 0.9405 | 0.9583 | 0.9493 | 264 | 0.9526 | -0.0032 |

## Most common classification errors

| True emotion | Predicted as | Count |
|---|---|---:|
| sadness | joy | 36 |
| sadness | anger | 32 |
| joy | sadness | 27 |
| anger | sadness | 22 |
| anger | joy | 19 |
| joy | anger | 17 |
| joy | love | 17 |
| fear | sadness | 16 |
| sadness | fear | 16 |
| fear | joy | 14 |

Representative text examples for common error pairs are in `common_error_examples.csv`.

## Confusion matrix

Counts by true class (rows) and predicted class (columns), in the order sadness, joy, love, anger, fear, surprise:

| True \ Predicted | sadness | joy | love | anger | fear | surprise |
|---|---:|---:|---:|---:|---:|---:|
| sadness | 3,026 | 36 | 10 | 32 | 16 | 4 |
| joy | 27 | 3,404 | 17 | 17 | 13 | 4 |
| love | 5 | 5 | 644 | 1 | 0 | 1 |
| anger | 22 | 19 | 5 | 1,353 | 8 | 3 |
| fear | 16 | 14 | 2 | 7 | 1,021 | 4 |
| surprise | 1 | 2 | 2 | 1 | 5 | 253 |

See `test_confusion_matrix.png` for a plotted matrix.

## Generalization and overfitting interpretation

Test Macro F1 is 0.04 percentage points higher than validation; there is no observed validation-to-test Macro-F1 drop.

This is an independent split from the same source corpus, not an external SMS evaluation. Strong held-out results indicate generalization within this dataset distribution; they do not establish equivalent performance on real SMS messages.

## Artifacts

- `test_metrics.json`: full test and validation metrics, gaps, error pairs, and artifact integrity checks.
- `test_confusion_matrix.csv` and `test_confusion_matrix.png`.
- `common_error_examples.csv`: up to three representative messages per observed error pair.

No V1 files, baseline artifacts, selected model artifacts, or application files were modified.
