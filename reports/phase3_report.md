# EMOTIS — Phase 3: Error Analysis and Explainability

> Generated: `2026-12-25T05:15:01.425127+00:00`  
> Diagnostic only: no model was tuned, replaced or saved, and the test set was not opened.

## 1. Validation errors

The frozen Linear SVM makes **179 errors in 1,987 rows** (accuracy 0.9099, Macro F1 0.8847, identical to Phase 2).

### Confusion pairs

| True | Predicted | Count | Share of errors | Share of true class |
| --- | --- | --- | --- | --- |
| joy | love | 29 | 16.2% | 4.1% |
| sadness | anger | 13 | 7.3% | 2.4% |
| love | joy | 12 | 6.7% | 6.9% |
| fear | surprise | 12 | 6.7% | 5.7% |
| joy | sadness | 11 | 6.1% | 1.6% |
| sadness | joy | 10 | 5.6% | 1.8% |
| sadness | fear | 10 | 5.6% | 1.8% |
| anger | sadness | 10 | 5.6% | 3.7% |
| fear | joy | 10 | 5.6% | 4.7% |
| joy | anger | 7 | 3.9% | 1.0% |

![Confusion pairs](figures/12_validation_confusion_pairs.png)

### Negation

- Negation words in the model's vocabulary: **0 of 11**.
- Deleting every negation word leaves the model input unchanged in **594 of 594** rows that contain one.
- "Deciding word" is the term contributing most to the prediction; it counts as negated if a negation word appears in the 3 words before it.

| Group | Rows | Errors | Error rate |
| --- | --- | --- | --- |
| Contains negation | 594 | 54 | 9.1% |
| No negation | 1393 | 125 | 9.0% |
| Deciding word negated | 140 | 12 | 8.6% |
| Deciding word not negated | 1847 | 167 | 9.0% |

### Unknown vocabulary

1,923 of 15,999 content words (12.0%) are unknown to the model; 1 row(s) have no known feature at all.

| Share of unknown words | Rows | Errors | Error rate |
| --- | --- | --- | --- |
| 0% | 1030 | 82 | 8.0% |
| 0-10% | 164 | 17 | 10.4% |
| 10-25% | 571 | 60 | 10.5% |
| >25% | 222 | 20 | 9.0% |

### Low-margin predictions

Margin = top score minus second score. It is not a probability. Rows below 1.0 are 29.4% of validation and hold 84.9% of errors.

| Margin | Rows | Errors | Error rate |
| --- | --- | --- | --- |
| 0-0.25 | 135 | 62 | 45.9% |
| 0.25-0.5 | 123 | 39 | 31.7% |
| 0.5-1 | 327 | 51 | 15.6% |
| 1-1.5 | 405 | 21 | 5.2% |
| 1.5-2 | 412 | 5 | 1.2% |
| >=2 | 585 | 1 | 0.2% |

![Error by margin](figures/13_validation_error_by_margin.png)

### Model agreement

| Group | Rows | Errors | Error rate |
| --- | --- | --- | --- |
| All three models agree | 1774 | 106 | 6.0% |
| At least one disagrees | 213 | 73 | 34.3% |

All three models are wrong on 125 rows, giving the same wrong answer on 106. Another model is right on 54 SVM errors.

### Message length

| Group | Rows | Errors | Error rate |
| --- | --- | --- | --- |
| 1-8 words | 324 | 25 | 7.7% |
| 9-16 words | 623 | 40 | 6.4% |
| 17-25 words | 542 | 46 | 8.5% |
| 26+ words | 498 | 68 | 13.7% |

### Potential label noise

**24 candidates** (all three models agree on a different label and SVM margin >= 1.0). Candidates for human review, not confirmed label errors. The models share features and training labels, so they can also be wrong together. See `phase3_label_review_candidates.csv`.

## 2. Five-fold cross-validation (training data only)

15,920 rows, stratified, seed 42. Vocabulary, IDF, class weights and classifier were re-fitted in every fold using the frozen Phase 2 settings.

| Model | Macro F1 (mean ± SD) | Accuracy (mean ± SD) |
| --- | --- | --- |
| Linear SVM (selected) | 0.8777 ± 0.0081 | 0.9071 ± 0.0056 |
| Logistic Regression | 0.8745 ± 0.0090 | 0.9003 ± 0.0071 |
| Multinomial NB | 0.8180 ± 0.0062 | 0.8605 ± 0.0058 |

| Fold | Fit rows | Held-out rows | Vocabulary | SVM Macro F1 | SVM Macro F1 on its own fit rows |
| --- | --- | --- | --- | --- | --- |
| 1 | 12736 | 3184 | 6837 | 0.8760 | 0.9877 |
| 2 | 12736 | 3184 | 6802 | 0.8837 | 0.9873 |
| 3 | 12736 | 3184 | 6759 | 0.8876 | 0.9872 |
| 4 | 12736 | 3184 | 6827 | 0.8740 | 0.9872 |
| 5 | 12736 | 3184 | 6822 | 0.8672 | 0.9873 |

SVM minus Logistic Regression, Macro F1 by fold: +0.0059, -0.0038, +0.0153, -0.0048, +0.0031.

| Emotion | SVM F1 (mean ± SD) |
| --- | --- |
| sadness | 0.9379 ± 0.0048 |
| joy | 0.9238 ± 0.0069 |
| love | 0.8282 ± 0.0111 |
| anger | 0.9075 ± 0.0111 |
| fear | 0.8771 ± 0.0098 |
| surprise | 0.7917 ± 0.0318 |

![CV per class](figures/14_cv_per_class_f1.png)

Out-of-fold SVM errors: 1,479. Most common: joy → love (253), love → joy (143), sadness → joy (119), sadness → anger (106), joy → sadness (98). Label-review candidates in training data: 146 (flagged in `phase3_cv_oof_predictions.csv`).

## 3. Explainability

Score = intercept + Σ (TF-IDF value × coefficient). This is exact for a linear model.

- Checked 11,922 scores across 1,987 validation messages.
- Largest difference from the SVM's own decision score: **8.9e-16**.
- Prediction mismatches: **0**.

![Top terms](figures/15_top_terms_per_emotion.png)

**"I'm happy"** → joy (runner-up anger, margin 1.57)

| Part | Contribution to joy |
| --- | --- |
| intercept | -0.3809 |
| happy | +1.0689 |
| **score** | **+0.6881** |

**"I'm not happy"** → joy (runner-up anger, margin 1.57)

| Part | Contribution to joy |
| --- | --- |
| intercept | -0.3809 |
| happy | +1.0689 |
| **score** | **+0.6881** |

**"I feel nervous but excited about tomorrow"** → fear (runner-up love, margin 2.76)

| Part | Contribution to fear |
| --- | --- |
| intercept | -0.7347 |
| nervous | +1.4274 |
| feel nervous | +1.2236 |
| tomorrow | +0.0182 |
| excited | -0.0792 |
| feel | -0.2947 |
| **score** | **+1.5606** |

## 4. Behaviour tests

**These are handwritten probes, not a representative performance benchmark.** Neutral and unknown-vocabulary cases have no correct answer among the six emotions, so they pass if the margin is low (below 1.0).

| Category | Passed |
| --- | --- |
| negation | 1 / 8 |
| slang | 7 / 8 |
| emoji | 1 / 8 |
| neutral | 7 / 8 |
| unknown_vocabulary | 6 / 6 |

| Category | Message | Expected | Predicted | Margin | Terms the model saw | Result |
| --- | --- | --- | --- | --- | --- | --- |
| negation | I'm not happy | sadness / anger | joy | 1.57 | happy | **fail** |
| negation | I am not happy with how you treated me | sadness / anger | anger | 0.19 | happy, treated | pass |
| negation | I don't feel loved anymore | sadness | love | 2.86 | feel loved, loved, feel, anymore | **fail** |
| negation | I'm not scared anymore, I feel great | joy | fear | 1.22 | scared, feel, anymore, great | **fail** |
| negation | I am not angry with you, I'm glad you called | joy / love | anger | 0.34 | angry, glad, called | **fail** |
| negation | I never feel excited about anything these days | sadness | joy | 2.51 | feel excited, excited, days, feel | **fail** |
| negation | It was not a pleasant evening | sadness / anger | joy | 2.48 | pleasant, evening | **fail** |
| negation | I can't say I'm satisfied with the service | sadness / anger | joy | 1.91 | satisfied, say, service | **fail** |
| slang | omg im so hyped for tonight | joy / surprise | joy | 0.04 | tonight | pass |
| slang | ngl that was lit, best night ever | joy | joy | 0.29 | night, lit, best | pass |
| slang | im so pissed off rn | anger | anger | 4.25 | pissed | pass |
| slang | wtf dude u ditched me again | anger / sadness | anger | 0.14 | u | pass |
| slang | luv u loads babe xoxo | love | joy | 0.01 | loads, u | **fail** |
| slang | feelin kinda down today tbh | sadness | sadness | 0.09 | kinda, today, feelin | pass |
| slang | im freaking out about the exam lol | fear | fear | 0.10 | exam, freaking, lol | pass |
| slang | no way!! u got the job?! | surprise / joy | joy | 0.17 | job, u, way, got | pass |
| emoji | 😢😢😢 | sadness | joy | 0.20 | (none) | **fail** |
| emoji | 😡 | anger | joy | 0.20 | (none) | **fail** |
| emoji | ❤️❤️ | love | joy | 0.20 | (none) | **fail** |
| emoji | 😱😱 | fear / surprise | joy | 0.20 | (none) | **fail** |
| emoji | He left this morning 😭💔 | sadness | joy | 0.20 | morning, left | **fail** |
| emoji | We won the match 🎉😄 | joy | joy | 0.82 | won, match | pass |
| emoji | Great, another delay 😡 | anger | joy | 0.12 | great | **fail** |
| emoji | Look what they gave me 😲 | surprise | joy | 0.75 | gave, look | **fail** |
| neutral | Meeting moved to 5pm tomorrow | low margin | sadness | 0.14 | meeting, moved, tomorrow | pass |
| neutral | Your OTP is 482913. Do not share it. | low margin | fear | 0.03 | share | pass |
| neutral | ok | low margin | joy | 2.73 | ok | **fail** |
| neutral | I'm at the bus stop | low margin | joy | 0.10 | stop, bus | pass |
| neutral | Please send me the address | low margin | joy | 0.25 | send, address | pass |
| neutral | Your parcel will arrive between 2 and 4 | low margin | sadness | 0.03 | arrive | pass |
| neutral | Can you pick up milk on the way home? | low margin | fear | 0.05 | milk, pick, home, way | pass |
| neutral | The invoice is attached | low margin | joy | 0.67 | attached | pass |
| unknown_vocabulary | asdfgh qwerty zxcvb | low margin | joy | 0.20 | (none) | pass |
| unknown_vocabulary | brb gtg ttyl | low margin | joy | 0.20 | (none) | pass |
| unknown_vocabulary | Bahut khushi hui yaar | low margin | joy | 0.20 | (none) | pass |
| unknown_vocabulary | Estoy muy triste hoy | low margin | joy | 0.20 | (none) | pass |
| unknown_vocabulary | K8 thx cya l8r | low margin | joy | 0.20 | (none) | pass |
| unknown_vocabulary | 7349 1182 5560 | low margin | joy | 0.20 | (none) | pass |

## 5. Limits

- Validation was already used to choose among the Phase 2 candidates, so validation figures are slightly optimistic.
- Nearly all rows contain "feel" or "feeling"; results may not carry over to everyday SMS.
- Coefficients show what the model uses, not what causes an emotion.
