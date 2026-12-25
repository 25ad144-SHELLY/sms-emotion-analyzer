# EMOTIS — Phase 3 Quality Control Report

> Generated: `2026-12-25T05:16:30.562130+00:00`  
> Overall Status: **`PASS`** (`47/47` checks passed)

Behaviour-test failures are findings about the model and do not fail QC.

| Check | Status | Detail |
| --- | --- | --- |
| `lock:load_split_rejects_test` | **PASS** | TestSetLockedError raised |
| `lock:blocks_open` | **PASS** | decoy file |
| `lock:blocks_pathlib` | **PASS** | decoy file |
| `lock:blocks_pandas` | **PASS** | decoy file |
| `lock:blocks_numpy` | **PASS** | decoy file |
| `lock:training_script_refuses` | **PASS** | exit=1 |
| `static_no_test_reference:ml/evaluation/run_phase3.py` | **PASS** | none found |
| `static_no_test_reference:ml/evaluation/error_analysis.py` | **PASS** | none found |
| `static_no_test_reference:ml/evaluation/cross_validation.py` | **PASS** | none found |
| `static_no_test_reference:ml/evaluation/behaviour_tests.py` | **PASS** | none found |
| `static_no_test_reference:ml/evaluation/verify_phase3.py` | **PASS** | none found |
| `static_no_test_reference:ml/explainability/explain.py` | **PASS** | none found |
| `runtime_log:phase3_run_opened_no_test_file` | **PASS** | 23 repo files opened, 0 protected |
| `validation_metrics_match_phase2` | **PASS** | macro_f1=0.884728, accuracy=0.909914 |
| `errors_reconcile` | **PASS** | 179 errors in model, report, CSV and pairs |
| `groups_cover_all_rows:margin` | **PASS** | rows=1987, errors=179 |
| `groups_cover_all_rows:unknown_vocabulary` | **PASS** | rows=1987, errors=179 |
| `groups_cover_all_rows:length` | **PASS** | rows=1987, errors=179 |
| `groups_cover_all_rows:agreement` | **PASS** | rows=1987, errors=179 |
| `groups_cover_all_rows:negation` | **PASS** | rows=1987, errors=179 |
| `negation_finding_reproduced` | **PASS** | negated and plain text give identical input |
| `label_review_follows_rule` | **PASS** | 24 candidates |
| `cv_each_train_row_once` | **PASS** | 15920 rows, fold sizes=[3184, 3184, 3184, 3184, 3184] |
| `cv_scores_match_saved_predictions` | **PASS** | max difference=5.0e-07 over 15 scores |
| `cv_fold1_refit_reproduces` | **PASS** | 3184 predictions, vocabulary=6837 |
| `cv_vocabulary_is_per_fold` | **PASS** | [6837, 6802, 6759, 6827, 6822] vs full-train 8218 |
| `cv_uses_no_validation_text` | **PASS** | 0 validation messages in CV data |
| `contributions_plus_intercept_equal_score` | **PASS** | 11922 scores, max difference=8.9e-16 |
| `no_feature_message_equals_intercept` | **PASS** | emoji-only message |
| `behaviour_results_reproduced` | **PASS** | negation 1/8; slang 7/8; emoji 1/8; neutral 7/8; unknown_vocabulary 6/6 |
| `behaviour_all_categories_present` | **PASS** | 38 cases |
| `behaviour_disclaimer_in_report` | **PASS** | present |
| `figure:12_validation_confusion_pairs.png` | **PASS** | 1370x709 |
| `figure:13_validation_error_by_margin.png` | **PASS** | 1152x722 |
| `figure:14_cv_per_class_f1.png` | **PASS** | 1267x687 |
| `figure:15_top_terms_per_emotion.png` | **PASS** | 2146x1314 |
| `unchanged:models/baseline_best.joblib` | **PASS** | sha256=10f010c5662c9d46... |
| `unchanged:models/tfidf_linearsvm.joblib` | **PASS** | sha256=10f010c5662c9d46... |
| `unchanged:models/tfidf_logreg.joblib` | **PASS** | sha256=c9dff36c2f61a6d2... |
| `unchanged:models/tfidf_mnb.joblib` | **PASS** | sha256=ca54d56c6ff81657... |
| `unchanged:models/tfidf_vectorizer.joblib` | **PASS** | sha256=0c19d5d8a6df45f2... |
| `unchanged:reports/baseline_report.json` | **PASS** | sha256=f17c159f3f815460... |
| `unchanged:reports/baseline_report.md` | **PASS** | sha256=8a4bb93b6d93c622... |
| `unchanged:ml/data/processed/train_clean.csv` | **PASS** | sha256=1095a3815b2da02f... |
| `unchanged:ml/data/processed/validation_clean.csv` | **PASS** | sha256=d40f04df02de070b... |
| `no_new_model_files` | **PASS** | 5 files |
| `runtime_log:qc_opened_no_test_file` | **PASS** | 29 repo files opened, 0 protected |
