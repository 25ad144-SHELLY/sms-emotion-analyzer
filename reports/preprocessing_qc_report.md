# EMOTIS — Preprocessing Quality Control Report

> Generated: `2026-12-25T04:51:45.969146+00:00`  
> Overall Status: **`PASS`** (`37/37` checks passed)

| Check | Status | Detail |
| --- | --- | --- |
| `raw_immutable:training.csv` | **PASS** | sha256=9AF92BFF5ECF13E7... |
| `raw_immutable:validation.csv` | **PASS** | sha256=2374B76079E0FCBA... |
| `raw_immutable:test.csv` | **PASS** | sha256=265F29B7BE3D682A... |
| `schema:train_clean` | **PASS** | cols=['text', 'label'] |
| `non_empty:train_clean` | **PASS** | empty=0 |
| `all_6_labels:train_clean` | **PASS** | labels=[0, 1, 2, 3, 4, 5] |
| `schema:validation_clean` | **PASS** | cols=['text', 'label'] |
| `non_empty:validation_clean` | **PASS** | empty=0 |
| `all_6_labels:validation_clean` | **PASS** | labels=[0, 1, 2, 3, 4, 5] |
| `schema:test_clean` | **PASS** | cols=['text', 'label'] |
| `non_empty:test_clean` | **PASS** | empty=0 |
| `all_6_labels:test_clean` | **PASS** | labels=[0, 1, 2, 3, 4, 5] |
| `test_rows_preserved` | **PASS** | clean=2000, raw=2000 |
| `test_labels_preserved_order` | **PASS** | 1:1 exact label sequence match |
| `zero_dups:train_clean` | **PASS** | exact_dups=0 |
| `zero_conflicts:train_clean` | **PASS** | conflicts=0 |
| `zero_dups:validation_clean` | **PASS** | exact_dups=0 |
| `zero_conflicts:validation_clean` | **PASS** | conflicts=0 |
| `zero_overlap:train_vs_val` | **PASS** | overlap=0 |
| `zero_overlap:train_vs_test` | **PASS** | overlap=0 |
| `zero_overlap:val_vs_test` | **PASS** | overlap=0 |
| `removed_csv_reconciles` | **PASS** | csv=(80,13,0) vs delta=(80,13,0) |
| `honest_split_ratio_flag` | **PASS** | ratio=79.97:9.98:10.05, exact_80_10_10_retained=False |
| `plot:final_class_distribution.png` | **PASS** | bytes=168,521, dims=2664x1238, std=60.2 |
| `plot:final_split_distribution.png` | **PASS** | bytes=145,627, dims=2421x1201, std=55.5 |
| `unit:literal_html_entity` | **PASS** | got='cats & dogs "happy"' expected='cats & dogs "happy"' |
| `unit:literal_html_tag` | **PASS** | got='i feel really good' expected='i feel really good' |
| `unit:literal_url` | **PASS** | got='check <URL> now!' expected='check <URL> now!' |
| `unit:stripped_href_http` | **PASS** | got='i stopped feeling exhausted <URL> provokingbeauty' expected='i stopped feeling exhausted <URL> provokingbeauty' |
| `unit:stripped_amp` | **PASS** | got='cooped up & restless' expected='cooped up & restless' |
| `unit:emoji_punct_negation` | **PASS** | got='I am NOT sad 😢!!!' expected='I am NOT sad 😢!!!' |
| `unit:split_contraction_neg` | **PASS** | got='i do not feel okay' expected='i do not feel okay' |
| `unit:merged_contraction_neg` | **PASS** | got='i am sure i did not fail' expected='i am sure i did not fail' |
| `unit:ambiguous_ill_preserved` | **PASS** | got='finding out that i am not ill' expected='finding out that i am not ill' |
| `unit:ambiguous_were_preserved` | **PASS** | got='we were very glad' expected='we were very glad' |
| `unit:ambiguous_id_preserved` | **PASS** | got='id feel better' expected='id feel better' |
| `unit:stopwords_preserved` | **PASS** | got='i am not going to be afraid of it' expected='i am not going to be afraid of it' |
