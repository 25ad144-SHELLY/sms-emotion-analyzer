# Step 5: emoji, stretched words and slang

Rules and acceptance criteria were fixed first in [`../PROTOCOL.md`](../PROTOCOL.md). All numbers are in `results.json`, the checks in `checks.json`.

## Summary
We tested whether rewriting informal text into words the model knows, just before prediction, makes its answers better.
**No rule met all the criteria, so none is recommended for the app now.** The app and the model are unchanged.

| Topic | Best rule | Decision | Why |
|---|---|---|---|
| Stretched words ("happyyyy") | ST1 | **rejected, narrowly** | Repairs altered words almost completely, but two real training messages became wrong and none became right |
| Slang ("gr8", "feelin") | SL2 | **rejected** | Only 2 more of 16 test sentences were right; the model is unsure about most of them in plain English too |
| Emoji | EM3 | **promising, unproven** | Helps if at least 56% of emoji match the message's emotion. No labelled data shows whether they do |

These results come from altered training messages. **They say nothing about accuracy on real SMS, which has never been measured.**

## 1. Background
The model is a linear SVM over words and word pairs it saw at least three times in training. Any other spelling is invisible to it.

- People lengthen words mostly when the word carries feeling, so stretched words are often the ones that matter [1].
- Turning non-standard spellings into standard words before analysis is an established approach to short messages [2].
- Emoji carry sentiment [3], but readers disagree about what the same emoji means [4], so a fixed emoji dictionary is risky.
- Altering a text in a known way and watching the answer is an established way to test language models beyond accuracy [5].

The labelled training data (15,920 messages) can hardly show the effect directly: it has **no emoji**, and only 74 messages contain a
letter repeated three or more times, mostly "sooo". "luv", "gr8", "thx" and "xoxo" never occur.

## 2. Method
**Data.** Training split only: 5-fold cross-validation, 3 repeats, with the frozen Phase 2 settings refitted on each training part. The test set, the
SMS sheets and all unlabelled SMS were not used. Validation was reserved for rules that qualified; none did, so it was not used either.

**Alterations.** Held-out labelled messages were changed in ways that keep their meaning, then scored with and without each rule.
The word that decided the model's answer was stretched (worst case), or a random word, or one letter was added; "-ing" became "-in";
vowels were dropped (covered by no rule, on purpose). For emoji, one that matches or contradicts the label was added.

**Rules.**

| ID | Rule |
|---|---|
| ST0 | Cut 3+ equal letters to 2 (control) |
| ST1 | Turn an unknown word with 3+ equal letters into the most common known word it can be shortened to |
| ST2 | ST1, also for 2 equal letters ("angryy") |
| SL1 / SL2 | A fixed list of abbreviations / the list plus "feelin" to "feeling" |
| CHAR | No rewriting; the model also learns from parts of words (comparison) |
| EM1 | Replace each emoji by a word, always (the Phase 4 map) |
| EM2 | Keep the answer, but mark it uncertain if an emoji contradicts it |
| EM3 | EM1 if the text alone is uncertain, otherwise EM2 |

**Measures.** Macro F1 (all six emotions count equally) and the error rate of confident answers. Intervals are 95% paired bootstrap intervals over
messages. The 72 handwritten probe sentences were frozen before the first run.

## 3. Results
![Left: Macro F1 before and after each rule. Right: accuracy of the emoji rules by share of matching emoji.](figure.png)

### 3.1 Stretched words
Stretching one word can ruin an answer: if it is the deciding word, Macro F1 falls from 0.878 to 0.245.

| Altered messages | No rule | ST0 | ST1 | ST2 | CHAR |
|---|---|---|---|---|---|
| Deciding word stretched | 0.245 | 0.267 | **0.878** | 0.878 | 0.598 |
| Random word stretched | 0.785 | 0.789 | **0.878** | 0.878 | 0.831 |
| One extra letter | 0.245 | 0.266 | 0.266 | **0.878** | 0.598 |
| Unaltered messages | 0.878 | 0.878 | 0.878 | 0.878 | 0.869 |

- ST1 restored everything lost (gain +0.633, interval +0.623 to +0.642, better in 15 of 15 folds). Simply cutting letters (ST0) recovered 3%.
- **This is close to guaranteed by the design.** The stretched word was a known word, and shortening is nearly its exact inverse. The result
  shows that the rule rarely picks a wrong word; it does not show how people really stretch words.
- CHAR copes partly by itself, but costs 0.009 on ordinary messages.
- Held-out sentences: right answers rose from 1 to 13 of 16. One control got worse: "okkkk" became "ok", which the model confidently calls joy.

**Why it was rejected.** ST1 changed the text of about 39 real training messages. Across the three repeats, two different messages became wrong and none became
right. One reads "i feel like i am carrying him suuuper low too": the rule correctly made it "super", and the model then read "super low" as
joy. So the repair was right and the model was not. Two messages are too few to prove harm, but the criterion was set in advance and is not relaxed here.

### 3.2 Slang
| Altered messages | Rows | Original text | No rule | SL1 | SL2 |
|---|---|---|---|---|---|
| "-ing" written "-in" | 8,971 | 0.873 | 0.827 | 0.827 | **0.858** |
| Vowels dropped | 15,920 | 0.878 | 0.254 | 0.255 | 0.255 |
| Words from the list (*circular*) | 1,887 | 0.876 | 0.843 | 0.876 | 0.876 |

- SL2 recovered 69% of the loss from "-in" spellings (gain +0.032, interval +0.026 to +0.038).
- A fixed list only helps with the words on it: spellings it has never seen gained nothing (0.254 to 0.255).
- On real training messages SL2 made seven different messages wrong and none right.
- **Spelling is not the main problem.** In the 16 held-out sentences, SL2 rewrote 15, but right answers rose only from 3 to 5. "ily more than
  anything" became "i love you more than anything", which the model calls joy, uncertain. It is unsure about ordinary short
  messages, probably because they look little like its training messages, 98.7% of which contain "feel".

### 3.3 Emoji
The app ignores emoji today. Whether using them helps depends on how often an emoji matches the message's emotion.

| | Emoji ignored | EM1 | EM2 | EM3 |
|---|---|---|---|---|
| Accuracy if the emoji matches | 90.7% | 98.0% | 90.7% | 96.9% |
| Accuracy if it contradicts | 90.7% | 64.5% | 90.7% | 82.9% |
| **Match rate needed for better accuracy** | - | 78% | never better | **56%** |
| Match rate needed for equally reliable confident answers | - | 80% | 17% | 68% |
| Confident answers at 80% matching | 80.1% | 83.4% | 62.3% | 75.3% |

- The row "equally reliable confident answers" was added after the first results were seen. It is not in the protocol and changed no decision.
- Always trusting emoji (EM1) is risky: a contradicting emoji overturns many correct answers.
- EM3 is the safer design. Even so, below a 68% match rate its confident answers would be less reliable than today's.
- Held-out emoji sentences: right answers rose from 0 to 8 of 10 with EM1 and EM3, and stayed at 0 with EM2. One sarcastic control got worse:
  "Great, my flight is cancelled 😊" became confident joy.
- The matching and contradicting emoji were assigned by the experiment. **Their real match rate in SMS is unknown.**

### 3.4 Decisions
| Criterion | ST0 | ST1 | ST2 | SL1 | SL2 |
|---|---|---|---|---|---|
| A. No harm on ordinary messages | yes | yes | yes | yes | yes |
| B. Recovers at least half the loss | no | yes | yes | no | yes |
| C. Confident answers stay reliable | no | yes | yes | yes | yes |
| D. Held-out sentences improve | no | yes | yes | no | no |
| E. No net harm on real examples | yes | **no** | **no** | **no** | **no** |
| **Decision** | rejected | rejected | rejected | rejected | rejected |

EM1 and EM2 are not promising; EM3 is promising but unproven. An emoji rule could not qualify here, whatever its result.

## 4. Limitations
1. Alterations are simulated. Real messages combine several, in ways not covered here.
2. Training messages are longer and more uniform than SMS, and nearly all contain "feel".
3. Real labelled examples were very few, so criterion E rests on a handful of messages.
4. The rules, alterations and probe sentences have the same author, so probe results are probably optimistic.
5. Contradicting emoji were chosen evenly at random. Real mismatches, such as sarcasm, follow patterns.
6. Intervals cover the choice of messages, not every source of variation. Several rules were compared.
7. Shortening a word loses its emphasis, which may itself carry information [1].

## 5. Recommendations
1. **Leave the app as it is.** Stretched words mostly produce "Uncertain" today: 15 of 16 held-out sentences, and none confidently wrong.
2. **Retest ST1 first** once labelled SMS exist. It is the strongest candidate and cheap to add in `backend/app/text.py`.
3. **Collect messages with emoji, with consent, and label them**, to measure the match rate EM3 depends on. The current SMS corpus has none.
4. **Do not extend the slang list.** Training data that resembles SMS would help more.

## 6. Reproduce
From the repository root, about three minutes in total. The three `run.py` commands can run at the same time.

```powershell
.venv\Scripts\python.exe experiments\step5_informal_text\run.py 42
.venv\Scripts\python.exe experiments\step5_informal_text\run.py 43
.venv\Scripts\python.exe experiments\step5_informal_text\run.py 44
.venv\Scripts\python.exe experiments\step5_informal_text\analyse.py
.venv\Scripts\python.exe experiments\step5_informal_text\verify.py
.venv\Scripts\python.exe experiments\step5_informal_text\figure.py
```

Checks: the baseline equals the stored Phase 4 baseline for every message; Macro F1 matches scikit-learn; a separate refit and a second full run gave
identical answers; Phase 1-3 files are unchanged; no test, SMS or validation file was opened.

## References
1. Brody, S. & Diakopoulos, N. (2011). [Cooooooooooooooollllllllllllll!!!!!!!!!!!!!! Using Word Lengthening to Detect Sentiment in Microblogs](https://aclanthology.org/D11-1052/). *EMNLP*, 562-570.
2. Han, B. & Baldwin, T. (2011). [Lexical Normalisation of Short Text Messages: Makn Sens a #twitter](https://aclanthology.org/P11-1038/). *ACL-HLT*, 368-378.
3. Kralj Novak, P., Smailović, J., Sluban, B. & Mozetič, I. (2015). [Sentiment of Emojis](https://doi.org/10.1371/journal.pone.0144296). *PLOS ONE*, 10(12), e0144296.
4. Miller, H. et al. (2016). ["Blissfully Happy" or "Ready to Fight": Varying Interpretations of Emoji](https://www.brenthecht.com/publications/ICWSM2016_emoji.pdf). *ICWSM*, 259-268.
5. Ribeiro, M. T., Wu, T., Guestrin, C. & Singh, S. (2020). [Beyond Accuracy: Behavioral Testing of NLP Models with CheckList](https://aclanthology.org/2020.acl-main.442). *ACL*, 4902-4912.
