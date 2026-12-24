# EMOTIS — Phase 3: Quality Control Verification Report

> Generated: `2026-12-24T15:12:34.668945+00:00`  
> Overall Status: **`PASS`** (`36/36` checks passed)

| Check | Status | Detail |
| --- | --- | --- |
| `raw_hash_immutable:training.csv` | **PASS** | sha256=9AF92BFF5ECF13E7... matches baseline=9AF92BFF5ECF13E7... and audit_report |
| `raw_hash_immutable:validation.csv` | **PASS** | sha256=2374B76079E0FCBA... matches baseline=2374B76079E0FCBA... and audit_report |
| `raw_hash_immutable:test.csv` | **PASS** | sha256=265F29B7BE3D682A... matches baseline=265F29B7BE3D682A... and audit_report |
| `row_count:train` | **PASS** | actual=16000, reported=16000 |
| `columns:train` | **PASS** | actual=['text', 'label'], reported=['text', 'label'] |
| `class_counts:train` | **PASS** | all 6 class counts exact match |
| `within_split_exact_dups:train` | **PASS** | actual=1, reported=1 |
| `within_split_exact_conflicts:train` | **PASS** | actual=30, reported=30 |
| `row_count:validation` | **PASS** | actual=2000, reported=2000 |
| `columns:validation` | **PASS** | actual=['text', 'label'], reported=['text', 'label'] |
| `class_counts:validation` | **PASS** | all 6 class counts exact match |
| `within_split_exact_dups:validation` | **PASS** | actual=0, reported=0 |
| `within_split_exact_conflicts:validation` | **PASS** | actual=2, reported=2 |
| `row_count:test` | **PASS** | actual=2000, reported=2000 |
| `columns:test` | **PASS** | actual=['text', 'label'], reported=['text', 'label'] |
| `class_counts:test` | **PASS** | all 6 class counts exact match |
| `within_split_exact_dups:test` | **PASS** | actual=0, reported=0 |
| `within_split_exact_conflicts:test` | **PASS** | actual=0, reported=0 |
| `combined_total_rows` | **PASS** | actual=20000, audit=20000, eda=20000 |
| `csv_export:duplicate_records.csv` | **PASS** | csv_rows=104, actual=104, reported=104 |
| `csv_export:conflicting_labels.csv` | **PASS** | csv_rows=102, actual=102, reported=102 |
| `csv_export:cross_split_overlap.csv` | **PASS** | csv_rows=38, actual=38, reported=38 |
| `pairwise_exact_overlap:train_vs_validation` | **PASS** | actual=5, reported=5 |
| `pairwise_exact_overlap:train_vs_test` | **PASS** | actual=11, reported=11 |
| `pairwise_exact_overlap:validation_vs_test` | **PASS** | actual=3, reported=3 |
| `eda_train_word_count_stats` | **PASS** | actual=(min=2, med=17, mean=19.17, max=66) vs eda={'min': 2, 'p05': 5.0, 'p25': 11.0, 'median': 17.0, 'mean': 19.17, 'std': 10.99, 'p75': 25.0, 'p90': 35.0, 'p95': 41.0, 'p99': 52.0, 'max': 66} |
| `figure:01_split_proportions_and_counts.png` | **PASS** | size=166,080B, dims=2353x1181, pixel_std=62.6 |
| `figure:02_class_distribution_and_imbalance.png` | **PASS** | size=175,565B, dims=2620x1238, pixel_std=60.5 |
| `figure:03_data_quality_and_leakage.png` | **PASS** | size=190,919B, dims=2435x1186, pixel_std=63.5 |
| `figure:04_text_length_distributions.png` | **PASS** | size=330,163B, dims=2904x1950, pixel_std=50.8 |
| `figure:05_top_distinctive_terms_per_emotion.png` | **PASS** | size=302,666B, dims=3189x1879, pixel_std=67.6 |
| `figure:06_top_unigrams_bigrams_training.png` | **PASS** | size=237,328B, dims=3479x1352, pixel_std=43.4 |
| `figure:07_text_artifacts_and_noise_training.png` | **PASS** | size=172,566B, dims=2394x1187, pixel_std=41.4 |
| `figure:08_cross_split_label_conflict_examples.png` | **PASS** | size=109,478B, dims=1615x1364, pixel_std=50.7 |
| `markdown:audit_report.md` | **PASS** | bytes=5,760, bad_tokens=False |
| `markdown:eda_report.md` | **PASS** | bytes=6,216, bad_tokens=False |
