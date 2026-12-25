# Step 2 protocol: uncertainty and negation

Written before any Step 2 result was seen. The model is not retrained: only the decision to trust an answer changes.

## Data
- Comparison and choices: `train_clean.csv` only, stratified 5-fold, 3 repeats (seeds 42, 43, 44), frozen Phase 2 settings.
- Handwritten probes (`probes.py`): a design set, used while writing the rules, and a held-out set, scored after the rules are
  fixed. Both have the same author as the rules, so neither is a benchmark. A probe says only whether a warning is wanted; it
  is not an emotion label.
- `validation_clean.csv`: scored once, after the rules are fixed, as a secondary check. It chooses nothing.
- Never: the locked test set, the SMS sheets, any unlabelled SMS.

## Old policy
Uncertain if the margin is below 0.648 or no word is known. `possible_negation` (Phase 4 rule: a negation word at most 3
words before the deciding word) is a warning that leaves the status alone.

## Candidates
| ID | An otherwise confident answer becomes uncertain when |
|---|---|
| N0 | the Phase 4 negation rule fires |
| N1 | the deciding word is in the scope of a negation |
| N2 | the answer changes, or stops being confident, once the negated words are hidden from the model |
| S | the deciding word was seen in fewer than k training messages; k from 5, 10, 20, 40, 80 |
| M | a word for an emotion of opposite tone adds at least r times what the deciding word adds; r from 0.5, 0.75, 1 |
| D | Logistic Regression or Naive Bayes gives another emotion |

Scope follows the NegEx idea (Chapman et al., 2001): it starts after a negation word and ends at punctuation, at a word such as
"but", or after 5 words (NegEx's own window, not tuned). Phrases such as "not only" and "can't wait" do not start one.

## Acceptance
1. **S, M, D (errors the labels can show):** at the same number of extra warnings, the rule catches more errors than simply
   raising the margin threshold (95% paired bootstrap interval above zero), and warns on at most 2% of the correct,
   otherwise confident rows.
2. **Problems the labels cannot show** (negation, neutral text): on held-out probes the share caught rises by at least 25
   points, at most one more clearly emotional probe is flagged, and on training data
   - N1/N2 flag no more rows than N0;
   - S flags at most 2% of correct, otherwise confident rows.
3. Between N1 and N2: fewer mistakes (misses plus false alarms) on held-out probes; if equal, fewer training rows flagged.
4. Among the values of k or r that pass, the one with the fewest false warnings. If none passes, the rule is not added.

## Terms
- **False positive:** a warning on an answer that matches the dataset label. **False negative:** a confident answer that does not.
- Dataset labels mostly ignore negation, so for N rules these counts show a cost, not whether the warning was deserved.

## Amendment 1 (after the first training-only run, before any held-out probe or validation row was scored)
In the first run S, M and D failed rule 1. N1 and N2 failed rule 2, because they flagged more training rows (958 and 964)
than N0 (764). Two candidates are added; the acceptance rules stay as they were.

| ID | An otherwise confident answer becomes uncertain when |
|---|---|
| N1w3, N2w3 | as N1 and N2, with a scope of 3 words, the window Phase 4 already used |
| O | no emotion has a score above 0, so none of the six one-against-the-rest classifiers accepts the message |
