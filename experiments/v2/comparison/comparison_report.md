# EMOTIS V1 vs V2 — Fair Common-Set Comparison

Generated: 2026-12-26T09:12:16.193819+00:00

## Comparison method and eligibility

Both frozen models were evaluated on exactly the same eligible records: the V2 held-out test messages. V1 used its saved baseline vectorizer and classifier after applying its own `clean_text()` preprocessing once to each raw message. V2 used its saved combined word/character feature extractor directly on the raw messages, matching its training pipeline.

V2 sample creation excluded normalized message matches from all V1 raw training, validation, and test splits. This audit rechecked that rule before evaluation. No model was retrained or tuned.

- V2 test rows read: 10,000
- Distinct normalized V2 test messages: 10,000
- Eligible shared evaluation messages: 10,000
- Excluded due to overlap with any V1 raw split: 0
- Excluded due to duplicate normalized V2 test messages: 0
- Excluded due to empty text or unsupported label: 0

This is a shared common evaluation set for model comparison; it is the V2 test split, not the original V1 test split. It is independent of V1 train/validation/test records under the documented normalized-text matching rule.

## Overall results on the same messages

| Metric | V1 | V2 | V2 − V1 |
|---|---:|---:|---:|
| Accuracy | 0.9566 | 0.9701 | +0.0135 |
| Macro F1 | 0.9494 | 0.9639 | +0.0145 |
| Weighted F1 | 0.9566 | 0.9701 | +0.0135 |
| Balanced Accuracy | 0.9572 | 0.9676 | +0.0104 |

## Per-class metrics

| Emotion | V1 precision | V1 recall | V1 F1 | V2 precision | V2 recall | V2 F1 | F1 difference | Support |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| sadness | 0.9675 | 0.9523 | 0.9598 | 0.9771 | 0.9686 | 0.9728 | +0.0130 | 3,124 |
| joy | 0.9619 | 0.9650 | 0.9634 | 0.9782 | 0.9776 | 0.9779 | +0.0144 | 3,482 |
| love | 0.9253 | 0.9817 | 0.9527 | 0.9471 | 0.9817 | 0.9641 | +0.0114 | 656 |
| anger | 0.9594 | 0.9376 | 0.9484 | 0.9589 | 0.9596 | 0.9592 | +0.0109 | 1,410 |
| fear | 0.9397 | 0.9521 | 0.9458 | 0.9605 | 0.9596 | 0.9600 | +0.0142 | 1,064 |
| surprise | 0.9000 | 0.9545 | 0.9265 | 0.9405 | 0.9583 | 0.9493 | +0.0229 | 264 |

## Confusion matrices

The image shows both models on the identical messages; the CSV contains both sets of confusion counts.

![Comparative V1 and V2 confusion matrices](./comparative_confusion_matrix.png)

## Interpretation and limitations

The shared-set scores provide a direct paired comparison of the frozen models on the same examples. Differences can reflect both model capability and preprocessing choices, because each system uses its own established preprocessing and feature extraction as required.

The source is the same English Twitter emotion corpus, not an external SMS dataset. This comparison therefore measures within-corpus performance and cannot establish real-world SMS generalization. The V2 test data were previously used for V2's independent final test report, but not for training or tuning; this comparison reuses the frozen predictions on that same held-out set.

Artifact hashes before and after evaluation are recorded in `comparison_metrics.json` to verify that original model files were preserved.
