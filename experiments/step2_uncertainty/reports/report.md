# Step 2: uncertainty and negation

Rules and acceptance criteria: `../PROTOCOL.md`. All numbers: `results.json`. The model was not retrained or changed.
**The model still does not understand negation.** "I'm not happy" is still predicted as joy; the answer is now marked uncertain.

## Outcome
| Signal | Decision | Reason |
|---|---|---|
| Negation, 3-word scope (N1w3) | **added** | Meets every limit; 2 mistakes on held-out negation probes, N2w3 made 3 |
| Negation, 5-word scope (N1, N2) | rejected | Flagged more training rows (958, 964) than the Phase 4 rule (764) |
| Deciding word rarely seen in training (S) | rejected | No better than raising the margin threshold |
| Mixed emotions (M) | rejected | Same |
| Model disagreement (D) | rejected | Worse: caught 43 errors, a higher margin caught 62 |
| No score above zero (O) | rejected | Same as S; caught 7 errors, a higher margin caught 9 |
| Low margin, no known words | kept | Unchanged, threshold 0.648 |

## Dataset labels: false warnings and missed errors
False positive: a warning on an answer that matches the label. False negative: a confident answer that does not.

| Data | Policy | Answered confidently | Error when confident | False positives | False negatives |
|---|---|---|---|---|---|
| Training, 5-fold x 3 | Old status | 80.1% | 2.94% | 2,064 (14.3%) | 375 (25.4%) |
| | Old status + Phase 4 warning | 75.3% | 2.91% | 2,802 (19.4%) | 349 (23.6%) |
| | **New** | 75.6% | 2.90% | 2,760 (19.1%) | 349 (23.6%) |
| Validation, scored once | Old status | 82.7% | 3.71% | 225 (12.4%) | 61 (34.1%) |
| | Old status + Phase 4 warning | 76.8% | 3.67% | 338 (18.7%) | 56 (31.3%) |
| | **New** | 76.7% | 3.74% | 341 (18.9%) | 57 (31.8%) |

**Against these labels the negation rule has a cost and no clear benefit.** Of 722 extra training warnings, 26 were on wrong
answers (3.6%, against 2.9% for the rest). The labels mostly ignore negation, so they cannot show whether the warnings are
deserved. Only labelled SMS can.

## Handwritten probes: not a benchmark
| Held-out group | Wanted | Old status | Phase 4 warning counted | New |
|---|---|---|---|---|
| Negated | warning | 0 of 20 | 18 of 20 | **19 of 20** |
| Negation word, meaning kept | no warning | 1 of 10 warned | 4 of 10 warned | **1 of 10 warned** |
| Clear emotion | no warning | 1 of 20 warned | 1 of 20 warned | 1 of 20 warned |
| Neutral | warning | 19 of 20 | 19 of 20 | 19 of 20 |
| Unknown words | warning | 4 of 4 | 4 of 4 | 4 of 4 |
| Mixed emotions | warning | 2 of 6 | 2 of 6 | 2 of 6 |

All ten requested negation words were tried with seven feelings, with straight and curly apostrophes: 105 of 105 negated
sentences were flagged, and none of the 70 plain partners. These sentences are simple and regular, so expect less in real text.

**The held-out negation results are optimistic.** The probes were written before the list of phrases such as "couldn't be
happier", by the same author, and some of those phrases appear in both.

## Neutral messages
- All five requested examples ("Okay.", "I will reach at 5 PM.", "Meeting postponed to tomorrow.", "Thank you.", "Noted.") are
  already uncertain through the low margin.
- Abstaining is the right behaviour, and the margin does most of it. "ok", "sure", "hi", "fine" and "Received, will check."
  still come out as confident joy. In training these words really do occur with joy.
- No tested signal fixed this at an acceptable cost. A neutral class needs labelled neutral messages.

## Step 1 verification concern: resolved
Step 1 had changed `ml/preprocessing/preprocess.py`, which the Phase 4 check `earlier_phases_unchanged` requires to match the
tag `phase3-baseline`. That edit was undone. Curly apostrophes are now changed in `backend/app/text.py`, just before the frozen
cleaning runs, so `ml/`, `models/` and `reports/` match the tag and no verification script was changed.

Checked with the original scripts, run in a separate copy without the locked files so that saved reports were not overwritten:
**Phase 3 47 of 47, Phase 4 15 of 15.** Any later change to serving-time text belongs in `backend/`, with a before/after comparison.

## Limits
- Missed: "not at all really very happy" and "not really all that thrilled" (outside three words), and sarcasm.
- Rhetorical questions such as "Isn't this wonderful" can get a needless warning.
- Validation had been used in Phases 2 and 3, and Step 2 has now used it too. The Phase 4 plan's single secondary look at it should
  no longer be called fresh.
- The 0.648 threshold is still not set on SMS. No SMS accuracy is claimed.

## Reproduce
From the repository root; about 40 seconds each when the seeds run together:

    python experiments/step2_uncertainty/cross_validate.py 42      (also 43 and 44)
    python experiments/step2_uncertainty/analyse.py --final
