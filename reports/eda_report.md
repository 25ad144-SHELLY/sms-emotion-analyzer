# EMOTIS — Phase 2: Exploratory Data Analysis (EDA) Report

> Generated: `2026-12-24T14:58:51.208843+00:00`  
> Leakage policy: **Structural/audit checks** inspect all 3 splits; **all linguistic, vocabulary, n-gram, length-planning, and noise diagnostics** are computed strictly on `training.csv`.

## 1. Key Structural Highlights (from Phase 1 Audit)

- **Dataset size**: `20,000` rows (`80.00:10.00:10.00` split ratio).
- **Missing / empty / malformed values**: `0` across all 3 CSV files.
- **Combined duplicate rows**: `1` exact `(text, label)` extra rows; `52` exact `text` extra rows.
- **Conflicting labels**: `51` unique exact texts carry >1 emotion label across the combined corpus.
- **Cross-split overlap (leakage)**: `train∩val=5`, `train∩test=11`, `val∩test=3` exact unique texts.
- **Class imbalance**: `9.37×` (`joy` vs `surprise`) — **Moderate-to-high imbalance**.

## 2. Message Length Distribution (`training.csv` Only)

| Metric | Min | p05 | p25 | Median | Mean | Std | p75 | p90 | p95 | p99 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Words | 2 | 5 | 11 | 17 | 19.17 | 10.99 | 25 | 35 | 41 | 52 | 66 |
| Chars | 7 | 28 | 53 | 86 | 96.85 | 55.90 | 129 | 176 | 207 | 263 | 300 |

- Very short messages (`≤ 3` words): **53**
- Very long messages (`≥ 50` words): **243**
- Recommended neural `max_len`: **64–96 tokens** covers virtually all messages (raw word max = `66`; p99 = `52` words).

### Per-Emotion Length Profile (`training.csv` Only)

| Emotion | Count | Median Words | Mean Words | p95 Words | Max Words | Mean Chars |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `sadness` | 4,666 | 16 | 18.36 | 41 | 66 | 92.5 |
| `joy` | 5,362 | 18 | 19.50 | 40 | 64 | 98.5 |
| `love` | 1,304 | 19 | 20.70 | 41 | 63 | 104.0 |
| `anger` | 2,159 | 17 | 19.23 | 41 | 62 | 96.9 |
| `fear` | 1,937 | 17 | 18.84 | 41 | 60 | 96.1 |
| `surprise` | 572 | 18 | 19.97 | 42 | 60 | 101.7 |

## 3. Lexical & Vocabulary Profile (`training.csv` Only)

- **Total whitespace tokens**: `306,661`
- **Unique vocabulary size**: `15,212` (Type-Token Ratio: `0.0496`)
- **Hapax legomena (freq = 1)**: `7,813` (`51.36%` of vocabulary)
- **Tokens appearing ≥ 2 times**: `7,399` | **≥ 5 times**: `3,494`

**Top 15 Unigrams (English stopwords removed)**: `feel` (11,183), `feeling` (5,112), `like` (2,908), `im` (2,430), `just` (1,391), `really` (942), `know` (853), `time` (794), `little` (736), `people` (654), `want` (644), `think` (596), `ive` (587), `life` (551), `make` (523)

**Top 12 Bigrams (English stopwords removed)**: `feel like` (1,765), `im feeling` (920), `feeling little` (206), `like im` (193), `just feel` (188), `feel little` (174), `make feel` (167), `feeling like` (164), `feeling bit` (162), `href http` (151), `feel really` (147), `makes feel` (143)

## 4. Text Preprocessing State & Artifacts (`training.csv` Only)

| Pattern / Artifact | Count | % of Training Rows |
| --- | ---: | ---: |
| `contains_uppercase` | 0 | 0.00% |
| `contains_digits` | 0 | 0.00% |
| `contains_punctuation` | 0 | 0.00% |
| `contains_urls` | 0 | 0.00% |
| `contains_html_or_entities` | 0 | 0.00% |
| `contains_stripped_url_html_tokens` | 203 | 1.27% |
| `contains_stripped_html_entities` | 73 | 0.46% |
| `contains_non_ascii` | 0 | 0.00% |
| `contains_repeated_chars_3plus` | 127 | 0.79% |
| `contains_split_contractions_e_g_i_m` | 1,378 | 8.61% |
| `contains_merged_contractions_e_g_im` | 4,052 | 25.32% |
| `contains_apostrophe` | 0 | 0.00% |
| `contains_feel_or_feeling` | 15,783 | 98.64% |

## 5. Generated Visualizations (`reports/figures/`)

| File | Scope | Description |
| --- | --- | --- |
| `01_split_proportions_and_counts.png` | All splits (audit) | Row counts, uniqueness, and actual vs. 80:10:10 split ratio |
| `02_class_distribution_and_imbalance.png` | All splits (audit) | Class distribution, imbalance metrics, and chi-square stratification check |
| `03_data_quality_and_leakage.png` | All splits (audit) | Missing/duplicate/conflict counts and cross-split overlap matrix |
| `04_text_length_distributions.png` | Training only | Word/character histograms, per-class boxplots, and sequence coverage CDF |
| `05_top_distinctive_terms_per_emotion.png` | Training only | Top 10 TF-IDF lift terms per emotion confirming label mapping |
| `06_top_unigrams_bigrams_training.png` | Training only | Top unigrams, bigrams, and Zipf vocabulary rank-frequency curve |
| `07_text_artifacts_and_noise_training.png` | Training only | Prevalence of contractions, digits, URLs, emojis, and 'feel' anchor tokens |
| `08_cross_split_label_conflict_examples.png` | Combined (audit) | Co-occurrence heatmap of conflicting emotion label pairs |

## 6. Engineering Recommendations Before Model Training (No Actions Taken Yet)

1. **Leakage remediation strategy (decide before training)**: Review `reports/cross_split_overlap.csv` and `reports/conflicting_labels.csv`. Because raw files are preserved untouched, build a separate versioned processed split inside `ml/data/processed/` ONLY after your sign-off — and keep `test.csv` untouched (report both raw-test and deduplicated-test metrics if evaluating leakage impact).
2. **Corpus normalization & stripped-HTML artifacts**: This dataset is already lowercased and punctuation-stripped, with both **merged** (`im`, `didnt`) and **split** (`i m`, `don t`) contractions, stripped HTML/URL fragments (`href`, `http`, `www`, `nofollow` in `203` rows; `amp`/`nbsp`/`quot` in `73` rows), and `98.64%` of rows containing `'feel'/'feeling'`. For SMS production inference, ensure preprocessing handles apostrophes, casing, emojis, HTML/URL stripping, and non-`'feel'` everyday SMS phrasing (domain-shift risk!).
3. **Imbalance-aware modeling & evaluation**: With a ~`9.37×` imbalance ratio (`joy` vs `surprise`), optimize and select models using **Macro-F1** (not accuracy alone), track per-class Precision/Recall/F1 (especially `surprise` and `love`), and test `class_weight='balanced'` during baseline linear modeling.
4. **Do NOT silently drop duplicates or conflicts**: Document every deduplication or conflict-resolution rule explicitly as a reproducible preprocessing step in `ml/data/processed/`.
