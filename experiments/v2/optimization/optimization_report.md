# EMOTIS V2 Phase 3: Feature and SVM Optimization

Generated: 2026-12-26T08:58:17.245411+00:00

## Protocol

- Only `sampled/train.csv` and `sampled/validation.csv` were loaded.
- `sampled/test.csv` was not opened, evaluated, or used for selection.
- The saved Phase 2 baseline result and artifacts were reused; the baseline experiment was not repeated.
- Each vectorizer was fitted on training text only. Feature matrices are sparse CSR with `float32` values.
- Compare word (1,2), word (1,3), char (2,5), char (3,5), and combined best-word/best-char representations at C=1.
- Run the requested C sweep over the two highest-scoring feature representations, reusing C=1 results.
- Select by validation Macro F1; ties use Balanced Accuracy, then Accuracy.

Train rows: 80,000
Validation rows: 10,000
Total runtime: 237.17 seconds

## Feature comparison at C=1

| Feature configuration | Accuracy | Macro F1 | Balanced Accuracy | Sparse matrices (MiB) | Vectorize (s) | Fit (s) |
|---|---:|---:|---:|---:|---:|---:|
| combined_word_1_2_char_3_5 | 0.9698 | 0.9635 | 0.9649 | 199.0 | 20.95 | 14.55 |
| word_1_2 | 0.9698 | 0.9616 | 0.9648 | 19.5 | 4.12 | 4.19 |
| word_1_3 | 0.9691 | 0.9611 | 0.9646 | 23.5 | 6.67 | 5.10 |
| char_3_5 | 0.9575 | 0.9500 | 0.9564 | 179.9 | 18.92 | 12.68 |
| char_2_5 | 0.9561 | 0.9484 | 0.9556 | 224.2 | 22.33 | 15.09 |

### Per-class F1 by feature configuration (C=1)

| Feature configuration | sadness | joy | love | anger | fear | surprise |
|---|---:|---:|---:|---:|---:|---:|
| combined_word_1_2_char_3_5 | 0.9747 | 0.9758 | 0.9581 | 0.9608 | 0.9590 | 0.9526 |
| word_1_2 | 0.9762 | 0.9764 | 0.9585 | 0.9581 | 0.9590 | 0.9414 |
| word_1_3 | 0.9753 | 0.9751 | 0.9591 | 0.9583 | 0.9592 | 0.9396 |
| char_3_5 | 0.9649 | 0.9635 | 0.9436 | 0.9472 | 0.9438 | 0.9370 |
| char_2_5 | 0.9641 | 0.9619 | 0.9371 | 0.9466 | 0.9433 | 0.9373 |

The combined representation uses the best word and character options from the preceding C=1 validation comparisons. Its selected component ranges are included in `optimization_results.json`.

## C sweep on top feature representations

| Feature configuration | C | Accuracy | Macro F1 | Balanced Accuracy | Fit (s) |
|---|---:|---:|---:|---:|---:|
| combined_word_1_2_char_3_5 | 1.0 | 0.9698 | 0.9635 | 0.9649 | 14.55 |
| word_1_2 | 2.0 | 0.9706 | 0.9631 | 0.9637 | 5.20 |
| combined_word_1_2_char_3_5 | 2.0 | 0.9694 | 0.9623 | 0.9617 | 20.10 |
| combined_word_1_2_char_3_5 | 0.5 | 0.9688 | 0.9622 | 0.9659 | 17.75 |
| word_1_2 | 0.5 | 0.9693 | 0.9616 | 0.9670 | 3.12 |
| word_1_2 | 1.0 | 0.9698 | 0.9616 | 0.9648 | 4.19 |
| combined_word_1_2_char_3_5 | 0.1 | 0.9632 | 0.9563 | 0.9666 | 8.65 |
| word_1_2 | 0.1 | 0.9626 | 0.9556 | 0.9668 | 2.32 |

### Per-class F1 by tuned candidate

| Feature configuration | C | sadness | joy | love | anger | fear | surprise |
|---:|---:|---:|---:|---:|---:|---:|---:|
| combined_word_1_2_char_3_5 | 1.0 | 0.9747 | 0.9758 | 0.9581 | 0.9608 | 0.9590 | 0.9526 |
| word_1_2 | 2.0 | 0.9776 | 0.9763 | 0.9596 | 0.9583 | 0.9604 | 0.9466 |
| combined_word_1_2_char_3_5 | 2.0 | 0.9752 | 0.9753 | 0.9557 | 0.9604 | 0.9585 | 0.9484 |
| combined_word_1_2_char_3_5 | 0.5 | 0.9744 | 0.9746 | 0.9568 | 0.9585 | 0.9596 | 0.9492 |
| word_1_2 | 0.5 | 0.9757 | 0.9758 | 0.9558 | 0.9581 | 0.9586 | 0.9456 |
| word_1_2 | 1.0 | 0.9762 | 0.9764 | 0.9585 | 0.9581 | 0.9590 | 0.9414 |
| combined_word_1_2_char_3_5 | 0.1 | 0.9705 | 0.9694 | 0.9488 | 0.9517 | 0.9505 | 0.9468 |
| word_1_2 | 0.1 | 0.9685 | 0.9687 | 0.9448 | 0.9546 | 0.9524 | 0.9449 |

## Selected model — validation per-class F1

**combined_word_1_2_char_3_5 with C=1.0**

| Emotion | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| sadness | 0.9741 | 0.9754 | 0.9747 | 3,124 |
| joy | 0.9772 | 0.9744 | 0.9758 | 3,482 |
| love | 0.9413 | 0.9756 | 0.9581 | 657 |
| anger | 0.9649 | 0.9567 | 0.9608 | 1,409 |
| fear | 0.9613 | 0.9568 | 0.9590 | 1,064 |
| surprise | 0.9544 | 0.9508 | 0.9526 | 264 |

## Memory

Process working-set samples (MiB) are recorded in `optimization_results.json`. Sparse matrix sizes are reported for each feature configuration. Measurements are sampled checkpoints, not a continuous peak trace.

## Artifacts

- `feature_comparison.csv`: five representation comparison.
- `c_sweep.csv`: C values for the two selected feature configurations.
- `optimization_results.json`: complete metrics, per-class scores, confusion data, timings, and memory checkpoints.
- `selected_linear_svm.joblib` and `selected_feature_extractor.joblib`.
- `selected_validation_confusion.csv` and `selected_validation_confusion.png`.

The test set remains locked. Further tuning or final test evaluation requires a separately approved next step.
