# EMOTIS — Phase 2: TF-IDF Baseline Training Report

> Generated: `2026-12-25T04:55:14.607959+00:00`  
> Random seed: `42`  
> Test evaluations performed: **`1`** (must be 1)  
> Test used for tuning: **`False`**

## 1. Protocol

- Vectorizers were fitted on `ml/data/processed/train_clean.csv` only.
- Every candidate was scored on `validation_clean.csv` using Macro-F1.
- Tie-break: validation balanced accuracy.
- `test_clean.csv` was loaded only after the winner was frozen, then scored once.
- Raw and cleaned CSVs were not modified.

- Train rows: **15,920**
- Validation rows: **1,987**
- Test rows: **2,000**
- TF-IDF token pattern (preserves the `<URL>` sentinel as `<url>` after lowercase): `(?u)(?:<url>|\b\w+\b)`
- Candidates evaluated on validation: **96**

## 2. Selected Model

- **Family:** `Linear SVM`
- **Weighting:** `class_weight=balanced`
- **Vectorizer:** ngram=[1, 2], min_df=3, max_features=None, stop_words=english, sublinear_tf=True
- **Vocab size:** `8,218`  |  `<url>` in vocab: `True`
- **Artifact:** `models/baseline_best.joblib`

## 3. Validation vs One-Shot Test (Selected Model)

| Split | Accuracy | Balanced Acc. | Macro F1 | Weighted F1 | Love F1 | Surprise F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Validation | 0.9099 | 0.8952 | **0.8847** | 0.9104 | 0.8610 | 0.8095 |
| Test (locked) | 0.9055 | 0.8893 | **0.8697** | 0.9069 | 0.8102 | 0.7692 |

## 4. Per-Class Metrics — Selected Model

### Validation

| Emotion | Precision | Recall | F1 | Support |
| --- | ---: | ---: | ---: | ---: |
| `sadness` | 0.9375 | 0.9273 | 0.9324 | 550 |
| `joy` | 0.9414 | 0.9186 | 0.9299 | 700 |
| `love` | 0.8144 | 0.9133 | 0.8610 | 173 |
| `anger` | 0.9097 | 0.9231 | 0.9164 | 273 |
| `fear` | 0.8806 | 0.8389 | 0.8592 | 211 |
| `surprise` | 0.7727 | 0.8500 | 0.8095 | 80 |

### Test (one-shot)

| Emotion | Precision | Recall | F1 | Support |
| --- | ---: | ---: | ---: | ---: |
| `sadness` | 0.9492 | 0.9329 | 0.9410 | 581 |
| `joy` | 0.9545 | 0.9050 | 0.9291 | 695 |
| `love` | 0.7371 | 0.8994 | 0.8102 | 159 |
| `anger` | 0.8807 | 0.9127 | 0.8964 | 275 |
| `fear` | 0.8925 | 0.8527 | 0.8721 | 224 |
| `surprise` | 0.7143 | 0.8333 | 0.7692 | 66 |

## 5. Best Candidate Per Model Family (Validation)

| Family | Weighting | ngram | min_df | stop_words | max_features | Val Macro F1 | Val Bal. Acc. | Love F1 | Surprise F1 |
| --- | --- | --- | ---: | --- | --- | ---: | ---: | ---: | ---: |
| `Logistic Regression` | `class_weight=balanced` | [1, 2] | 3 | `english` | None | **0.8825** | 0.9093 | 0.8639 | 0.8132 |
| `Linear SVM` | `class_weight=balanced` | [1, 2] | 3 | `english` | None | **0.8847** | 0.8952 | 0.8610 | 0.8095 |
| `Multinomial Naive Bayes` | `sample_weight=balanced` | [1, 2] | 3 | `english` | None | **0.8291** | 0.8794 | 0.7859 | 0.6981 |

## 6. Default Vectorizer Sweep `(1,2)` / `min_df=2` / `stop_words=None`

| Model | Weighting | Val Macro F1 | Val Bal. Acc. | Love F1 | Surprise F1 |
| --- | --- | ---: | ---: | ---: | ---: |
| `Logistic Regression` | `class_weight=None` | 0.7474 | 0.6924 | 0.6493 | 0.5357 |
| `Logistic Regression` | `class_weight=balanced` | 0.8491 | 0.8678 | 0.8402 | 0.7719 |
| `Linear SVM` | `class_weight=None` | 0.8626 | 0.8465 | 0.8072 | 0.7843 |
| `Linear SVM` | `class_weight=balanced` | 0.8765 | 0.8787 | 0.8476 | 0.7853 |
| `Multinomial Naive Bayes` | `sample_weight=None` | 0.3304 | 0.3561 | 0.0452 | 0.0000 |
| `Multinomial Naive Bayes` | `sample_weight=balanced` | 0.7505 | 0.8129 | 0.7156 | 0.5867 |

## 7. Top 15 Validation Candidates

| Rank | Model | Weighting | ngram | min_df | stop_words | Val Macro F1 | Val Bal. Acc. |
| ---: | --- | --- | --- | ---: | --- | ---: | ---: |
| 1 | `Linear SVM` **← selected** | `class_weight=balanced` | [1, 2] | 3 | `english` | 0.8847 | 0.8952 |
| 2 | `Linear SVM` | `class_weight=balanced` | [1, 2] | 3 | `english` | 0.8847 | 0.8952 |
| 3 | `Linear SVM` | `class_weight=None` | [1, 1] | 2 | `None` | 0.8846 | 0.8755 |
| 4 | `Linear SVM` | `class_weight=None` | [1, 1] | 2 | `None` | 0.8846 | 0.8755 |
| 5 | `Linear SVM` | `class_weight=None` | [1, 1] | 3 | `None` | 0.8842 | 0.8750 |
| 6 | `Linear SVM` | `class_weight=None` | [1, 1] | 3 | `None` | 0.8842 | 0.8750 |
| 7 | `Linear SVM` | `class_weight=balanced` | [1, 2] | 2 | `english` | 0.8840 | 0.8941 |
| 8 | `Linear SVM` | `class_weight=balanced` | [1, 2] | 2 | `english` | 0.8840 | 0.8941 |
| 9 | `Linear SVM` | `class_weight=None` | [1, 1] | 2 | `english` | 0.8835 | 0.8775 |
| 10 | `Linear SVM` | `class_weight=None` | [1, 1] | 2 | `english` | 0.8835 | 0.8775 |
| 11 | `Logistic Regression` | `class_weight=balanced` | [1, 2] | 3 | `english` | 0.8825 | 0.9093 |
| 12 | `Logistic Regression` | `class_weight=balanced` | [1, 2] | 3 | `english` | 0.8825 | 0.9093 |
| 13 | `Logistic Regression` | `class_weight=balanced` | [1, 2] | 2 | `english` | 0.8821 | 0.9065 |
| 14 | `Logistic Regression` | `class_weight=balanced` | [1, 2] | 2 | `english` | 0.8821 | 0.9065 |
| 15 | `Linear SVM` | `class_weight=balanced` | [1, 1] | 2 | `english` | 0.8805 | 0.8919 |

## 8. Artifacts

- `baseline_best`: `models/baseline_best.joblib`
- `tfidf_vectorizer`: `models/tfidf_vectorizer.joblib`
- `tfidf_logreg`: `models/tfidf_logreg.joblib`
- `tfidf_linearsvm`: `models/tfidf_linearsvm.joblib`
- `tfidf_mnb`: `models/tfidf_mnb.joblib`
- `baseline_report_json`: `reports/baseline_report.json`
- `baseline_report_md`: `reports/baseline_report.md`
- `figure_val_macro_f1`: `reports/figures/09_baseline_val_macro_f1.png`
- `figure_per_class_f1`: `reports/figures/10_baseline_per_class_f1.png`
- `figure_confusion`: `reports/figures/11_baseline_confusion_matrices.png`
