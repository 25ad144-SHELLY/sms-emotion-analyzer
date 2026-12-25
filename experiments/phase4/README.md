# Phase 4 experiments (TF-IDF only)

Read `PROTOCOL.md` for the rules and `reports/phase4_interim_report.md` for results. To reproduce, from the repository root:

1. `python experiments/phase4/compute_scores.py 42` (also `43` and `44`; about 8 minutes when run together)
2. `python experiments/phase4/analyse.py`
3. `python experiments/phase4/evaluate_rules.py`
4. `python experiments/phase4/verify_and_report.py`

Labelling: `sms/LABELLING_GUIDE.md` and `sms/SOURCE.md`, then `sms/build_sheets.py` and `sms/merge_labels.py`.
