# Step 5 protocol: emoji, stretched words and slang

Written before any Step 5 model result was seen. Only word counts in the training text had been looked at.
Nothing here changes the app, the saved model or Phase 1-4 files.

## Question
Does changing informal text into words the model knows, just before prediction, make its answers better without
harming ordinary messages? The model itself is not retrained on changed text.

## What the training data can show
Counts in `train_clean.csv` (15,920 rows): no emoji and no digits; 74 rows with a letter repeated three or more times, mostly
"sooo"; "luv", "gr8", "thx", "pls", "2moro" and "xoxo" never occur. Naturally occurring labelled examples are therefore too few, so
the main evidence is a controlled experiment: labelled held-out rows are altered in a known way that keeps their meaning.
This measures whether a mechanism works. **It does not measure accuracy on real SMS.**

## Data
- `train_clean.csv` only: stratified 5-fold, 3 repeats (seeds 42, 43, 44), frozen Phase 2 settings refitted on each training part.
- `validation_clean.csv`: scored once, at the end, for the candidates that qualify. It chooses nothing.
- Handwritten probes (`probes.py`): synthetic, same author as the rules, frozen before the first run. Not a benchmark.
- Never: the locked test set, the SMS sheets, any unlabelled SMS as if it were labelled.

## Candidates
A word is "known" if it is in the vocabulary learned from the training part, or is an English stop word.

| ID | Change made before prediction |
|---|---|
| ST0 | every run of 3+ equal letters becomes 2; no word list (control) |
| ST1 | an unknown word with a run of 3+ letters becomes the most frequent known word reachable by cutting each run to 1 or 2 |
| ST2 | ST1, also for unknown words with a run of exactly 2 ("angryy") |
| SL1 | an unknown word in a fixed list of abbreviations is replaced by its meaning ("gr8" to "great") |
| SL2 | SL1, plus unknown "-in" to a known "-ing" word ("feelin") |
| CHAR | no text change; the model also gets character 3-5 grams (Phase 4 E1_char, C = 1). Shows whether a different model would cope by itself |
| EM1 | the fixed Phase 4 emoji map, always |
| EM2 | the answer stays, but becomes uncertain when a mapped emoji points to another emotion |
| EM3 | EM1 when the text alone is uncertain, EM2 when it is confident |

Slang with several meanings (sick, lit, fire, dead, salty) is left out of the list on purpose.

## Alterations of held-out rows
The code that alters text shares nothing with the code that repairs it, except where marked *circular*.

| ID | Alteration |
|---|---|
| stretch_key | the word that decided the baseline's answer gets 2-5 extra copies of one letter (last letter 50%, a vowel 30%, any letter 20%). The worst case |
| stretch_any | the same for one random content word. A milder case |
| stretch_light | the deciding word gets exactly 1 extra copy |
| gdrop | every "-ing" content word loses its "g" |
| vowels | the deciding word loses its vowels after the first letter ("angry" to "angr" is kept only if it changes). Not covered by any rule on purpose: it shows how far a fixed list reaches |
| listed | words from the slang list are replaced by their abbreviation. *Circular*: an upper limit, never evidence |
| emoji_agree | an emoji mapped to the row's own label is added |
| emoji_other | an emoji mapped to one of the other five emotions, chosen at random, is added |

Which alteration a row gets does not depend on whether the model was right. gdrop and listed use only rows where they apply.

## Measures
Macro F1 and accuracy, averaged over repeats; 95% paired bootstrap intervals over rows (1,000 resamples; they leave out refitting
variation, so fold wins are reported beside them). *Loss* = clean minus altered score of the baseline. *Recovered* = part of that loss the candidate wins back.
*Confident* = margin at least 0.648 and a known word. The negation rule is left out of these runs because it changes no answer.

For emoji there is no labelled evidence of how often an emoji matches the writer's emotion. So the *break-even agreement* is
reported: the share of emoji that must match the message's label before the rule helps more than it harms.

## Acceptance
A stretched-word or slang candidate **qualifies** only if all hold:
- **A, no harm:** on unaltered rows the 95% interval of the Macro F1 change stays above -0.002 and no emotion loses more than 0.005 F1.
- **B, works:** on a non-circular alteration it was made for (stretch_key for ST, gdrop for SL) it recovers at least 50% of the lost
  Macro F1, with the interval of the gain above zero.
- **C, trust:** on that alteration, the error rate of confident answers is at most 1 point above the baseline's on unaltered rows.
- **D, probes:** on held-out probes, at least 25 points more of its target group are right, and at most one control probe gets worse.
- **E, real examples:** among unaltered rows whose text it changes, no more answers become wrong than become right.

Among qualifying candidates of one kind, the one that changes the fewest unaltered rows is preferred, unless another recovers at least 10 points more.
An emoji rule **cannot qualify** without labelled messages containing emoji. The most it can reach is *promising*, if its break-even
agreement is at most 70% and criterion D holds.

"Qualifies" means "worth your decision", not "adopted". Nothing enters the app in this step.
All candidates are reported, including failures. Several are compared, so a borderline pass is weak evidence.
