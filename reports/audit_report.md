# EMOTIS — Phase 1: Dataset Audit Report

> Generated: `2026-12-24T14:58:44.352612+00:00`  
> Source directory: `ml/data/raw/` (read-only; SHA-256 verified)

## 1. File Integrity & Schema

| Split | File | Bytes | Columns | Data Rows | Malformed Rows | Encoding | BOM | Line Endings | SHA-256 (prefix) |
| --- | --- | ---: | --- | ---: | ---: | --- | --- | --- | --- |
| `train` | `training.csv` | 1,613,543 | `text, label` | 16,000 | 0 | UTF-8 | False | CRLF | `9AF92BFF5ECF13E7...` |
| `validation` | `validation.csv` | 198,705 | `text, label` | 2,000 | 0 | UTF-8 | False | CRLF | `2374B76079E0FCBA...` |
| `test` | `test.csv` | 201,183 | `text, label` | 2,000 | 0 | UTF-8 | False | CRLF | `265F29B7BE3D682A...` |

## 2. Row Counts & Actual Split Proportions

- **Total raw rows**: **20,000**
- **Actual split ratio**: **80.00:10.00:10.00** (target: `80.00:10.00:10.00`, exact match: `True`)
- **Globally unique normalized texts**: **19,948**

| Split | Rows | Actual % | Target % | Delta (pp) | Within-Split Unique Norm Texts |
| --- | ---: | ---: | ---: | ---: | ---: |
| `train` | 16,000 | 80.00% | 80.00% | +0.00 | 15,969 |
| `validation` | 2,000 | 10.00% | 10.00% | +0.00 | 1,998 |
| `test` | 2,000 | 10.00% | 10.00% | +0.00 | 2,000 |

## 3. Missing, Empty & Malformed Values

| Split | Pandas Null `text` | Pandas Null `label` | Empty `text` | Empty `label` | Whitespace-Only `text` | NA-like Whole Cell | Leading/Trailing WS `text` | Non-Int Labels |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `train` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `validation` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `test` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## 4. Duplicates & Conflicting Labels (Flagged — Zero Records Deleted)

| Scope | Rows | Unique Exact Texts | Exact `(text, label)` Extra Dups | Exact `text` Extra Dups | Norm `text` Extra Dups | Exact Conflict Texts (Rows) | Norm Conflict Texts (Rows) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `train` | 16,000 | 15,969 | 1 | 31 | 31 | 30 (60) | 30 (60) |
| `validation` | 2,000 | 1,998 | 0 | 2 | 2 | 2 (4) | 2 (4) |
| `test` | 2,000 | 2,000 | 0 | 0 | 0 | 0 (0) | 0 (0) |
| **`combined`** | **20,000** | **19,948** | **1** | **52** | **52** | **51 (102)** | **51 (102)** |

### Most Frequent Conflicting Label Pairs (Combined, Normalized Text)

| Emotion Pair | Conflicting Unique Texts |
| --- | ---: |
| joy vs love | 29 |
| fear vs surprise | 7 |
| anger vs fear | 5 |
| anger vs sadness | 4 |
| joy vs surprise | 3 |
| fear vs sadness | 3 |

## 5. Cross-Split Overlap (Leakage Check)

| Split Pair | Exact `text` Overlap (Unique) | Norm `text` Overlap (Unique) | Exact `(text, label)` Overlap | Second Split Rows Leaked (Exact) | Second Split Rows Leaked (%) | Cross-Pair Label Conflicts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `train_vs_validation` | 5 | 5 | 0 | 5 | 0.25% | 5 |
| `train_vs_test` | 11 | 11 | 0 | 11 | 0.55% | 11 |
| `validation_vs_test` | 3 | 3 | 0 | 3 | 0.15% | 3 |

- **3-way overlap (`train ∩ validation ∩ test`)**: `0` exact unique texts (`0` normalized, `0` exact `(text, label)` pairs).
- **Total unique normalized texts appearing in ≥2 splits**: `19` (`38` rows exported to `reports/cross_split_overlap.csv`).

## 6. Empirical Emotion Label Mapping (`training.csv` Only)

| Label ID | Mapped Emotion | Train Count | Top 8 Distinctive TF-IDF Lift Terms (`training.csv`) |
| ---: | --- | ---: | --- |
| `0` | **`sadness`** | 4,666 | sorry, miserable, punished, discouraged, exhausted, low, awkward, lethargic |
| `1` | **`joy`** | 5,362 | happy, good, pretty, glad, thankful, successful, confident, brave |
| `2` | **`love`** | 1,304 | loving, sympathetic, caring, nostalgic, longing, passionate, hot, horny |
| `3` | **`anger`** | 2,159 | irritable, angry, fucked, greedy, irritated, cranky, pissed, cold |
| `4` | **`fear`** | 1,937 | nervous, anxious, terrified, vulnerable, shaken, uncertain, scared, insecure |
| `5` | **`surprise`** | 572 | amazed, impressed, overwhelmed, curious, weird, surprised, shocked, funny |

## 7. Class Distribution & Imbalance Analysis

| Label | Emotion | Train Count (%) | Validation Count (%) | Test Count (%) | Combined Count (%) | Train Balanced Weight |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| `0` | `sadness` | 4,666 (29.16%) | 550 (27.50%) | 581 (29.05%) | 5,797 (28.98%) | 0.572 |
| `1` | `joy` | 5,362 (33.51%) | 704 (35.20%) | 695 (34.75%) | 6,761 (33.80%) | 0.497 |
| `2` | `love` | 1,304 (8.15%) | 178 (8.90%) | 159 (7.95%) | 1,641 (8.21%) | 2.045 |
| `3` | `anger` | 2,159 (13.49%) | 275 (13.75%) | 275 (13.75%) | 2,709 (13.54%) | 1.235 |
| `4` | `fear` | 1,937 (12.11%) | 212 (10.60%) | 224 (11.20%) | 2,373 (11.87%) | 1.377 |
| `5` | `surprise` | 572 (3.58%) | 81 (4.05%) | 66 (3.30%) | 719 (3.60%) | 4.662 |

- **Severity**: **Moderate-to-high imbalance**
- **Imbalance Ratio (max / min)** — Train: **9.37×**, Validation: **8.69×**, Test: **10.53×**, Combined: **9.40×**
- **Normalized Shannon Entropy** — Train: `0.8791`, Combined: `0.8785`
- **Gini Coefficient** — Train: `0.3569`, Combined: `0.3584`
- **Cross-Split Homogeneity Chi-Square Test**: `χ² = 11.2144`, `df = 10`, `p = 0.3411` (consistent at α=0.05: `True`, max shift train vs val: `1.69 pp`, train vs test: `1.24 pp`).

## 8. Exported Audit Artifacts (Non-Destructive)

- `reports/audit_report.json` — full machine-readable audit metrics & SHA-256 baselines
- `reports/audit_report.md` — this report
- `reports/duplicate_records.csv` — all flagged normalized-duplicate rows across splits
- `reports/conflicting_labels.csv` — all flagged rows whose normalized text carries >1 label
- `reports/cross_split_overlap.csv` — all flagged rows participating in cross-split text overlap
