# EMOTIS Phase 4: interim report (TF-IDF only)

> Generated `2026-12-25T05:40:55.636737+00:00`. Checks: **15/15 passed**.  
> Training data only. The validation and test sets were not used. SMS results are pending human labels.

## Nested cross-validation (5 folds x 3 repeats)

| System | Macro F1 | Gain over E0 | 95% interval | Folds won | Corrected t-test p | Love | Surprise | Decision |
|---|---|---|---|---|---|---|---|---|
| E0 | 0.8779 | - | - | - | - | 0.833 | 0.792 | reference |
| E1_C | 0.8810 | +0.0030 | +0.0002 to +0.0060 | 13/15 | 0.229 | 0.840 | 0.796 | meets rule |
| E1_char | 0.8753 | -0.0026 | -0.0060 to +0.0006 | 3/15 | 0.100 | 0.833 | 0.785 | does not meet rule |
| E1_logreg | 0.8760 | -0.0020 | -0.0050 to +0.0014 | 4/15 | 0.506 | 0.836 | 0.790 | does not meet rule |
| E1_all | 0.8810 | +0.0030 | +0.0002 to +0.0060 | 13/15 | 0.229 | 0.840 | 0.796 | meets rule |
| E2_keep | 0.8756 | -0.0023 | -0.0039 to -0.0007 | 1/15 | 0.093 | 0.827 | 0.789 | pending SMS labels (cost within 0.005) |
| E2_mark | 0.8595 | -0.0184 | -0.0217 to -0.0151 | 0/15 | 0.000 | 0.808 | 0.782 | rejected (costs more than 0.005) |
| E4_weight | 0.8762 | -0.0017 | -0.0030 to -0.0004 | 3/15 | 0.305 | 0.831 | 0.787 | does not meet rule |
| E4_offset | 0.8761 | -0.0018 | -0.0031 to -0.0004 | 3/15 | 0.229 | 0.831 | 0.787 | does not meet rule |
| E4_pair | 0.8762 | -0.0018 | -0.0032 to -0.0002 | 3/15 | 0.099 | 0.824 | 0.792 | does not meet rule |
| E4_combo | 0.8791 | +0.0011 | -0.0014 to +0.0035 | 10/15 | 0.693 | 0.836 | 0.794 | does not meet rule |

E1_all chose the same settings as E1_C in every fold, so it is not a second result: {'base|svm|0.3|1.0': 14, 'base|svm|0.1|1.0': 1}.

### How solid is the E1_C pass?

It meets the pre-set rule, but only just. With another bootstrap seed the interval is +0.0005 to +0.0061; gains by repeat are +0.0027, +0.0036, +0.0027. The corrected t-test, which allows for refitting variation, gives p = 0.23. Love gain interval +0.0010 to +0.0136; Surprise -0.0073 to +0.0158. Several systems were compared, so treat it as a small, unproven gain.

## Abstention (thresholds set on inner folds, measured on outer folds)

| Model | Target error | Share answered | Error when answering | Error among 'unsure' |
|---|---|---|---|---|
| E0 | 5% | 88.4% | 4.8% | 43.1% |
| E0 | 3% | 80.1% | 2.9% | 34.8% |
| E0 | 2% | 72.5% | 1.9% | 28.7% |
| E1_C / E1_all | 5% | 89.1% | 4.9% | 44.0% |
| E1_C / E1_all | 3% | 80.8% | 3.0% | 35.1% |
| E1_C / E1_all | 2% | 72.9% | 2.0% | 28.5% |

Calibration error for E0 probabilities: 0.364 for a plain softmax of SVM scores, 0.014 after calibration.

These figures describe text like the training data. They do not carry over to real SMS without checking.

## Negation rule

The rule flags 5.9% of training rows. Their error rate is 9.4%, against 9.3% for the rest, so against these labels the rule has no benefit. That is expected: the labels mostly ignore negation. Only human-labelled SMS can show whether it helps.

## Handwritten behaviour cases

38 probes already seen in Phase 3, written by the same author as the rules. **Not a benchmark.** Cells show correct / unsure / wrong. For neutral and unknown words, 'unsure' is the desired answer.

| System | negation | slang | emoji | neutral | unknown_vocabulary |
|---|---|---|---|---|---|
| E0 baseline | 1 / 0 / 7 | 7 / 0 / 1 | 1 / 0 / 7 | 0 / 0 / 8 | 0 / 0 / 6 |
| E2_keep | 1 / 0 / 7 | 7 / 0 / 1 | 1 / 0 / 7 | 0 / 0 / 8 | 0 / 0 / 6 |
| E2_mark | 2 / 0 / 6 | 8 / 0 / 0 | 1 / 0 / 7 | 0 / 0 / 8 | 0 / 0 / 6 |
| E3 emoji map | 1 / 0 / 7 | 7 / 0 / 1 | 8 / 0 / 0 | 0 / 0 / 8 | 0 / 0 / 6 |
| E0 + E2_rule + E3 + E5 | 0 / 7 / 1 | 1 / 7 / 0 | 8 / 0 / 0 | 0 / 6 / 2 | 0 / 6 / 0 |

The combined system uses the 3% threshold (0.648), which is provisional.

| Message | Expected | E0 baseline | Combined system | Why unsure |
|---|---|---|---|---|
| I'm not happy | sadness/anger | joy (wrong) | unsure (unsure) | deciding word is negated: happy |
| I am not happy with how you treated me | sadness/anger | anger (correct) | unsure (unsure) | low margin |
| I don't feel loved anymore | sadness | love (wrong) | unsure (unsure) | deciding word is negated: feel loved |
| I'm not scared anymore, I feel great | joy | fear (wrong) | unsure (unsure) | deciding word is negated: scared |
| I am not angry with you, I'm glad you called | joy/love | anger (wrong) | unsure (unsure) | deciding word is negated: angry; low margin |
| I never feel excited about anything these days | sadness | joy (wrong) | unsure (unsure) | deciding word is negated: feel excited |
| It was not a pleasant evening | sadness/anger | joy (wrong) | unsure (unsure) | deciding word is negated: pleasant |
| I can't say I'm satisfied with the service | sadness/anger | joy (wrong) | joy (wrong) |  |
| omg im so hyped for tonight | joy/surprise | joy (correct) | unsure (unsure) | low margin |
| ngl that was lit, best night ever | joy | joy (correct) | unsure (unsure) | low margin |
| im so pissed off rn | anger | anger (correct) | anger (correct) |  |
| wtf dude u ditched me again | anger/sadness | anger (correct) | unsure (unsure) | low margin |
| luv u loads babe xoxo | love | joy (wrong) | unsure (unsure) | low margin |
| feelin kinda down today tbh | sadness | sadness (correct) | unsure (unsure) | low margin |
| im freaking out about the exam lol | fear | fear (correct) | unsure (unsure) | low margin |
| no way!! u got the job?! | surprise/joy | joy (correct) | unsure (unsure) | low margin |
| 😢😢😢 | sadness | joy (wrong) | sadness (correct) |  |
| 😡 | anger | joy (wrong) | anger (correct) |  |
| ❤️❤️ | love | joy (wrong) | love (correct) |  |
| 😱😱 | fear/surprise | joy (wrong) | fear (correct) |  |
| He left this morning 😭💔 | sadness | joy (wrong) | sadness (correct) |  |
| We won the match 🎉😄 | joy | joy (correct) | joy (correct) |  |
| Great, another delay 😡 | anger | joy (wrong) | anger (correct) |  |
| Look what they gave me 😲 | surprise | joy (wrong) | surprise (correct) |  |
| Meeting moved to 5pm tomorrow | unsure | sadness (wrong) | unsure (unsure) | low margin |
| Your OTP is 482913. Do not share it. | unsure | fear (wrong) | unsure (unsure) | deciding word is negated: share; low margin |
| ok | unsure | joy (wrong) | joy (wrong) |  |
| I'm at the bus stop | unsure | joy (wrong) | unsure (unsure) | low margin |
| Please send me the address | unsure | joy (wrong) | unsure (unsure) | low margin |
| Your parcel will arrive between 2 and 4 | unsure | sadness (wrong) | unsure (unsure) | low margin |
| Can you pick up milk on the way home? | unsure | fear (wrong) | unsure (unsure) | low margin |
| The invoice is attached | unsure | joy (wrong) | joy (wrong) |  |
| asdfgh qwerty zxcvb | unsure | joy (wrong) | unsure (unsure) | no known words; low margin |
| brb gtg ttyl | unsure | joy (wrong) | unsure (unsure) | no known words; low margin |
| Bahut khushi hui yaar | unsure | joy (wrong) | unsure (unsure) | no known words; low margin |
| Estoy muy triste hoy | unsure | joy (wrong) | unsure (unsure) | no known words; low margin |
| K8 thx cya l8r | unsure | joy (wrong) | unsure (unsure) | no known words; low margin |
| 7349 1182 5560 | unsure | joy (wrong) | unsure (unsure) | no known words; low margin |

## Checks

| Check | Result | Detail |
|---|---|---|
| earlier_phases_unchanged | pass | 0 files differ from tag phase3-baseline |
| baseline_model_hash | pass | 10f010c5662c9d46 |
| test_split_refused | pass | TestSetLockedError |
| no_test_file_named_in_code | pass | none |
| validation_not_used_for_experiments | pass | none |
| every_row_predicted_in_each_repeat | pass | 15920 rows x 3 |
| no_fold_overlap | pass | 0 |
| macro_f1_matches_sklearn | pass | max difference 2.2e-16 |
| refit_reproduces:E0 | pass | 100.00% of 3184 predictions (repeat 2, fold 1) |
| refit_reproduces:E1_C | pass | 100.00% of 3184 predictions (repeat 2, fold 1) |
| emoji_map_never_changes_training_text | pass | 15920 of 15920 rows identical |
| unit:negation_marking | pass | scope and 'but' |
| unit:emoji | pass | modifiers, unknown and ambiguous |
| unit:unsure | pass | negated, plain and unknown |
| no_test_file_opened | pass | 25 repo files opened |
