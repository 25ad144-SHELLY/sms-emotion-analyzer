# EMOTIS Phase 4 protocol (TF-IDF only)

Written before any Phase 4 result was seen. DistilBERT is out of scope.

## Data
- Tuning and comparison: `train_clean.csv` only.
- Outer evaluation: stratified 5-fold, 3 repeats (seeds 42, 43, 44; seed 42 gives the Phase 3 folds).
- Every setting is chosen by stratified 3-fold inside each outer training part, by Macro F1.
- Validation: once, at the end, as a secondary check. Locked test set: never.
- External SMS: 200 development + 400 locked messages, labelled by people.

## Experiments
| ID | System |
|---|---|
| E0 | Phase 2 baseline: word 1-2 grams, English stopwords, balanced SVM, C=1 |
| E1_C | E0 with C tuned over 0.1, 0.3, 1, 3 |
| E1_char | E0 plus character 3-5 grams, C tuned |
| E1_logreg | Logistic Regression on E0 features, C tuned over 1, 3, 10, 30 |
| E1_all | Features (stopwords on/off, character grams), classifier and C all tuned |
| E2_keep | E0 keeping negation words |
| E2_mark | E0 marking content words up to 3 words after a negation (`happy_neg`) |
| E2_rule | E0, abstaining when the deciding word is negated |
| E3 | Fixed emoji-to-word map applied before TF-IDF |
| E4_weight | E0 with class weights raised to a tuned power (0.5, 1, 1.5) |
| E4_offset | E0 plus tuned per-class score offsets |
| E4_pair | E0 plus a joy-vs-love classifier used when those are the top two |
| E4_combo | All SVM settings above tuned together, plus offsets |
| E5 | Abstention thresholds and probability calibration, set on inner out-of-fold scores |

## Acceptance
1. E1 and E4: the 95% interval of the paired Macro F1 gain over E0 is above zero, Love or Surprise F1
   improves, and no other emotion loses more than 0.01 F1.
2. E2 and E3: Macro F1 falls by at most 0.005 in cross-validation AND results improve on the SMS
   development set. Until those labels exist the decision stays **pending**.
3. If nothing qualifies the baseline stays.

Interval: paired bootstrap over training rows (1,000 resamples), averaged over the 3 repeats. It does not
include refitting variation, so a corrected resampled t-test over the 15 folds is reported beside it.
Several systems are compared, so a borderline pass is weak evidence. All results are reported.

## Amendment 1 (after cross-validation, before any SMS label exists)
- SMS source is the NUS SMS Corpus (see `sms/SOURCE.md`), not the UCI collection, whose messages lack clear consent information.
- The corpus has no emoji, only emoticons. Emoji handling stays untested unless consented emoji messages are added.
- Claude read all 600 messages for privacy before labelling, including the 400 locked ones. The emoji map and negation rules
  were already committed (`44ed7db`) and must not be changed because of what was seen in the locked messages.
- `neutral` and `unclear` are not model classes. Emotion scores use messages labelled with one of the six emotions; abstention
  is judged on all messages except `unclear`.
