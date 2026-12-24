# EMOTIS — Leakage-Safe Preprocessing Report

> Generated: `2026-12-24T15:05:56.024529+00:00`  
> Raw files modified: **`False`** (SHA-256 verified)  
> Test dataset rows preserved: **`2,000 / 2,000`** (`100%` of original test rows & labels retained)

## 1. Final Dataset Sizes & Actual Split Percentages

> **Note:** The original raw dataset was exactly `80.00 : 10.00 : 10.00` (`20,000` rows). After removing `93` rows from `training` and `validation` (zero removed from `test`), the **actual cleaned ratio is `79.97:9.98:10.05`** (`19,907` rows).

| Split | Output File | Raw Rows | Removed | Clean Rows | Raw % | Actual Clean % | Delta (pp) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `train` | `ml/data/processed/train_clean.csv` | 16,000 | 80 | **15,920** | 80.00% | **79.9719%** | -0.0281 |
| `validation` | `ml/data/processed/validation_clean.csv` | 2,000 | 13 | **1,987** | 10.00% | **9.9814%** | -0.0186 |
| `test` | `ml/data/processed/test_clean.csv` | 2,000 | 0 | **2,000** | 10.00% | **10.0467%** | +0.0467 |
| **Total** | — | **20,000** | **93** | **19,907** | 100.00% | 100.0000% | 0.0000 |

## 2. Removal Breakdown (Logged in `reports/records_removed.csv`)

| Stage | Removal Reason | Train | Validation | Test | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| `post_cleaning` | `cross_split_duplicate_overlap_train_val` | 0 | 1 | 0 | **1** |
| `post_cleaning` | `cross_split_overlap_with_test` | 1 | 0 | 0 | **1** |
| `post_cleaning` | `exact_duplicate_within_split` | 2 | 0 | 0 | **2** |
| `pre_cleaning` | `conflicting_labels_within_split` | 60 | 4 | 0 | **64** |
| `pre_cleaning` | `cross_split_conflicting_overlap_train_val` | 5 | 5 | 0 | **10** |
| `pre_cleaning` | `cross_split_overlap_with_test` | 11 | 3 | 0 | **14** |
| `pre_cleaning` | `exact_duplicate_within_split` | 1 | 0 | 0 | **1** |

## 3. Stateless Text Cleaning Summary

| Split | Rows Changed | Literal HTML Unescaped | Literal Tags Stripped | Literal URLs → `<URL>` | Stripped HTML/URL → `<URL>` | Stripped Entities (`amp`/`lt`/`gt`) | Safe Contractions Expanded |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `train` | 5,212 | 0 | 0 | 0 | 206 | 79 | 5,001 |
| `validation` | 676 | 0 | 0 | 0 | 23 | 14 | 650 |
| `test` | 660 | 0 | 0 | 0 | 28 | 15 | 632 |

- **Stopwords removed**: `False`
- **Emojis & punctuation preserved**: `True`
- **Negation words preserved (and expanded explicitly from `don't`/`dont`/`didnt`/etc.)**: `True`

## 4. Contraction Normalization Investigation (`training.csv` Only)

Only **unambiguous** merged and split contractions were expanded (e.g., `im` → `i am`, `dont` → `do not`, `cant` → `cannot`, `i m` → `i am`, `didn t` → `did not`). Ambiguous tokens were intentionally kept untouched to avoid changing original meaning (e.g., `'finding out that i am not ill'` must never become `'i am not i will'`).

| Excluded Ambiguous Token | Train Rows | Reason Kept Unchanged |
| --- | ---: | --- |
| `ill` | 152 | Ambiguous: 'i will' vs adjective 'ill' (sick) — e.g. 'finding out that i am not ill'. |
| `were` | 289 | Ambiguous: 'we are' vs past tense verb 'were'. |
| `well` | 270 | Ambiguous: 'we will' vs adverb/noun 'well'. |
| `hell` | 29 | Ambiguous: 'he will' vs noun 'hell'. |
| `shell` | 7 | Ambiguous: 'she will' vs noun 'shell'. |
| `wed` | 4 | Ambiguous: 'we would' vs verb 'wed'. |
| `id` | 122 | Ambiguous: 'i would' vs 'i had' vs noun 'ID'. |
| `its` | 498 | Ambiguous: 'it is' vs 'it has' vs possessive pronoun 'its'. |
| `i d` | 32 | Ambiguous: 'i would' vs 'i had' (e.g. 'i d just had a nightmare'). |
| `it s` | 143 | Ambiguous: 'it is' vs 'it has'. |
| `he s` | 25 | Ambiguous: 'he is' vs 'he has'. |
| `she s` | 13 | Ambiguous: 'she is' vs 'she has'. |
| `that s` | 43 | Ambiguous: 'that is' vs 'that has'. |
| `there s` | 21 | Ambiguous: 'there is' vs 'there has'. |
| `what s` | 8 | Ambiguous: 'what is' vs 'what has'. |
| `who s` | 6 | Ambiguous: 'who is' vs 'who has'. |
| `thats` | 99 | Ambiguous: 'that is' vs 'that has'. |
| `whats` | 26 | Ambiguous: 'what is' vs 'what has'. |
| `hes` | 56 | Ambiguous: 'he is' vs 'he has'. |
| `shes` | 49 | Ambiguous: 'she is' vs 'she has'. |
| `aint` | 5 | Ambiguous dialectal negation: 'am not' / 'is not' / 'are not' / 'have not'. |

## 5. Final Class Distribution

| Label | Emotion | Train Clean (%) | Validation Clean (%) | Test Clean (%) | Combined Clean (%) |
| ---: | --- | ---: | ---: | ---: | ---: |
| `0` | `sadness` | 4,659 (29.27%) | 550 (27.68%) | 581 (29.05%) | 5,790 (29.09%) |
| `1` | `joy` | 5,340 (33.54%) | 700 (35.23%) | 695 (34.75%) | 6,735 (33.83%) |
| `2` | `love` | 1,283 (8.06%) | 173 (8.71%) | 159 (7.95%) | 1,615 (8.11%) |
| `3` | `anger` | 2,151 (13.51%) | 273 (13.74%) | 275 (13.75%) | 2,699 (13.56%) |
| `4` | `fear` | 1,923 (12.08%) | 211 (10.62%) | 224 (11.20%) | 2,358 (11.85%) |
| `5` | `surprise` | 564 (3.54%) | 80 (4.03%) | 66 (3.30%) | 710 (3.57%) |

- **Final Train Imbalance Ratio (`joy` / `surprise`)**: **`9.4681×`**

## 6. Post-Preprocessing Integrity Checks

- `raw_files_sha256_unchanged`: **`True`**
- `test_row_count_preserved`: **`True`**
- `test_labels_identical_order`: **`True`**
- `all_6_labels_present_train`: **`True`**
- `all_6_labels_present_validation`: **`True`**
- `all_6_labels_present_test`: **`True`**
- `zero_empty_cleaned_texts`: **`True`**
- `zero_exact_dups_train`: **`True`**
- `zero_exact_dups_validation`: **`True`**
- `zero_label_conflicts_train`: **`True`**
- `zero_label_conflicts_validation`: **`True`**
- `zero_overlap_train_validation`: **`True`**
- `zero_overlap_train_test`: **`True`**
- `zero_overlap_validation_test`: **`True`**

## 7. Representative Before/After Cleaning Examples (`training.csv` Only)

- **Before:** `i feel they are pretty safe on my blog img src http s`
  **After:**  `i feel they are pretty safe on my blog <URL> s`
- **Before:** `i am bloging again i am sitting here feeling content with my dogs amp cat etc and i know that how lucky we are the truth is we`
  **After:**  `i am bloging again i am sitting here feeling content with my dogs & cat etc and i know that how lucky we are the truth is we`
- **Before:** `i just wish okay so i was thinking about it earlier today and heres the thing being all cooped up amp restless has made me feel so needy`
  **After:**  `i just wish okay so i was thinking about it earlier today and heres the thing being all cooped up & restless has made me feel so needy`
- **Before:** `i stopped feeling so exhausted a href http provokingbeauty`
  **After:**  `i stopped feeling so exhausted <URL> provokingbeauty`
- **Before:** `i didnt feel humiliated`
  **After:**  `i did not feel humiliated`
- **Before:** `im grabbing a minute to post i feel greedy wrong`
  **After:**  `i am grabbing a minute to post i feel greedy wrong`
- **Before:** `ive been feeling a little burdened lately wasnt sure why that was`
  **After:**  `i have been feeling a little burdened lately was not sure why that was`
- **Before:** `ive been taking or milligrams or times recommended amount and ive fallen asleep a lot faster but i also feel like so funny`
  **After:**  `i have been taking or milligrams or times recommended amount and i have fallen asleep a lot faster but i also feel like so funny`
