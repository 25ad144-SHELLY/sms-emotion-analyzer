# EMOTIS: improvement audit (Phase A)

Date: 25 December 2026. Branch: `phase-6-frontend` at `a1bae50`.

No existing file was changed for this audit. The locked test files, the Phase 1 exports that quote test rows, and the private SMS sheets were not opened. Every message used in a check was made up.

## 1. Summary

EMOTIS works and its foundations are sound. **No critical problem was found.** Four findings are rated high:

1. **Phone apostrophes break the text cleaning (M1).** "I can't be happy" gets a negation warning; "I can’t be happy", as most phones type it, gets none and is shown as **Joy, Confident**.
2. **Negated messages can still be called "confident" by the API (M2).** Only the website corrects this.
3. **Accuracy on real SMS is unknown (M3).** This needs the two human annotators.
4. **Message text from Batch stays in the browser's navigation history (S1),** even after "Clear history".

There is also a cheap gain: batch analysis repeats one lookup for every message. Without it, scoring 100 messages takes about 6 ms instead of 436 ms (P1).

Many of the requested features already exist. Section 6 lists what is there and what is missing.

## 2. Current implementation

| Part | What it is |
|---|---|
| Data | Twitter-style emotion texts: 15,920 training, 1,987 validation and 2,000 locked test rows |
| Model | TF-IDF (1-2 word phrases, English stop words) and a balanced Linear SVM with 8,218 features |
| Backend | FastAPI with four endpoints. The model file is accepted only if its checksum matches. |
| Frontend | React and TypeScript, five pages. History is kept in the browser only. |
| Experiments | Phase 4: nested cross-validation, an emoji map, negation rules and abstention, on training data only |
| SMS evaluation | 200 development and 400 locked messages prepared; human labels pending |

Text is cleaned the same way in training and in the backend, through one shared function, `clean_text`.

### Results already on record

| Measure | Macro F1 | Accuracy |
|---|---|---|
| Validation | 0.8847 | 0.9099 |
| Test (single use, already spent) | 0.8697 | 0.9055 |
| 5-fold cross-validation, Linear SVM | 0.8777 ± 0.0081 | 0.9071 |
| 5-fold cross-validation, Logistic Regression | 0.8745 ± 0.0090 | 0.9003 |
| 5-fold cross-validation, Naive Bayes | 0.8180 ± 0.0062 | 0.8605 |

These describe text like the training data, **not SMS**.

## 3. Strengths

- The test set is guarded in code, and its single evaluation is recorded.
- Word contributions are exact: they matched the model's own scores to within 8.9e-16 on 11,922 scores.
- Scores are never presented as probabilities, in the API or on the website.
- The backend never logs message text or repeats it in error messages.
- Experiments had acceptance rules written in advance, and weak or failed results were reported.
- 78 backend and 95 frontend tests pass.
- CSV downloads are protected against formula injection.

## 4. Findings

Priorities: **Critical** (data loss, a breach or wrong core results for everyone), **High** (misleads users or breaks a stated requirement), **Medium** (clear benefit), **Low** (tidying).

### Machine learning

| ID | Priority | Finding | Evidence |
|---|---|---|---|
| M1 | High | `clean_text` does not recognise curly apostrophes (’). Contractions are not expanded, stray letters such as "t" and "m" become model features, and negation is missed. | 0 of 79 contraction entries cover ’. "I can't be happy": margin 1.57 with a warning. "I can’t be happy": 0.76, confident, no warning. |
| M2 | High | The model cannot see negation, because all negation words are removed as stop words. The API still returns `status: confident` and only adds a warning. | "I am not angry." gives anger, margin 2.99, confident |
| M3 | High | There is no labelled SMS evaluation, so SMS accuracy and the 0.648 threshold are unproven. | 98.7% of training rows contain "feel"; none contain punctuation or emoji |
| M4 | Medium | The negation warning misses some cases and raises false alarms. | Missed: "aint happy", "hardly happy", "not at all really very happy". False: "No, I am happy", "No problem, love you". |
| M5 | Medium | Some neutral words look confident. The margin alone cannot detect missing emotion. | "ok" 2.73, "fine" 1.75, "sure" 1.27, "hi" 1.15, all joy and confident |
| M6 | Medium | Emoji are ignored. A Phase 4 emoji map exists but is not used by the backend. | "😭" gives joy, uncertain. The map scored 8 of 8 on handwritten cases, which is not independent proof. |
| M7 | Medium | Stretched words and common slang are unknown. | "happyyyy", "angryyy", "luv", "gr8", "omg" |
| M8 | Low | With no known words, the answer is always joy. It is marked uncertain, but still names an emotion. | "zzzz" gives joy |
| M9 | Low | Cleaning rules made for blog text can alter SMS. | "5 lt of milk" becomes "5 < of milk"; "I <really love> you" becomes "I you" |

**About M1:** the training text contains no apostrophes at all, straight or curly. Converting ’ to ' before cleaning would therefore leave the training data, the model and all recorded results exactly as they are.

### Backend

| ID | Priority | Finding | Evidence |
|---|---|---|---|
| P1 | Medium | Batch prediction builds a full explanation for every message, including the list of all 8,218 feature names each time. | 436 ms per 100 messages, 349 ms of it for that list. One combined pass takes 6 ms with identical scores. |
| B1 | Low | The body size is not limited before parsing. | A 20 MB request is read in full before it is refused |
| B2 | Low | Any `Host` header is accepted, which allows a known trick (DNS rebinding) for reaching local servers from a website. | `Host: evil.example` returned 200 |
| B3 | Low | The API docs page loads files from the internet. | cdn.jsdelivr.net, fastapi.tiangolo.com |

B1 and B2 matter little while the server stays on `127.0.0.1`. They become **high** if it is ever put online, along with the missing login and rate limit.

### Privacy

| ID | Priority | Finding | Evidence |
|---|---|---|---|
| S1 | High | Opening Explain from Batch, Analyzer or History puts the message in the browser's navigation state. It survives leaving the page, and "Clear history" does not remove it. For batch messages this conflicts with your rule not to store them in browser history. | Text still present after leaving and going back |
| S2 | Medium | History is saved by default as readable text. The History page and README say so, but the Analyzer only shows "Saved in History" afterwards. | Seen in the browser's local storage |
| S3 | Medium | The locked test data, and exports that quote it, are in the repository, including on GitHub. The lock prevents accidents, not deliberate use. | Listed on `origin/development` |
| S4 | Low | The annotators' Excel sheets are ignored by Git only on this computer. | The rule is in `.git/info/exclude`, not in the project |

No passwords, keys or personal paths were found in the frontend before it was committed.

### Frontend

| ID | Priority | Finding |
|---|---|---|
| F1 | Medium | Backend replies are not checked before use. If a field changed, the page would fail with a general message. |
| F2 | Medium | Frontend types are a hand-written copy of the backend's, and no test compares them. |
| F3 | Low | Analyzing the same message three times saves three entries. |
| F4 | Low | The same alert box is written separately in three places, and the filter checkbox in three. |
| F5 | Low | Accessibility was checked with my own audit in Edge only, never with a real screen reader. |

### Project setup

| ID | Priority | Finding |
|---|---|---|
| R1 | Medium | There is no main README, so a visitor to the repository gets no introduction or setup guide. |
| R2 | Medium | Nothing runs the tests automatically when code changes. |
| R3 | Medium | No licence file, and the training data's source and licence are not stated in the documents reviewed. This matters for a competition. |
| R4 | Low | `tfidf_linearsvm.joblib` is an exact copy of `baseline_best.joblib`. The Phase 3 scripts use the model files, so keep it. |
| R5 | Low | `docs/` and the top-level `tests/` folder are empty. |

No unnecessary dependencies were found. `react-is` is not imported by our code, but the chart library requires it.

### Frontend and backend differences

- The backend calls a negated message "confident"; the website shows "May be reversed" (M2). Other users of the API could be misled.
- Limits match: 2,000 characters and 100 messages per request. The website sends larger files in groups.

## 5. Technical limits that code alone cannot fix

- **Neutral messages:** without labelled neutral examples, the app can abstain but cannot learn a neutral class.
- **Negation:** in training data, negated messages have about the same error rate as others (9.4% against 9.3%), so the labels mostly ignore negation. Retraining on them cannot teach it. Marking negated words lowered Macro F1 by 0.018.
- **Emoji:** neither the training data nor the SMS corpus contains any, so improvement cannot be proven with the data available.
- **Test set:** its single use is spent. New results must come from cross-validation, the one planned validation check and the labelled SMS set.

## 6. Requested features compared with today

### Analyzer (Phase C)
| Already there | Missing |
|---|---|
| Clear result, three trust badges, reasons for uncertainty, error messages, four examples, all screen sizes, no percentages | Clear/reset button; more varied examples |

### Explain (Phase D)
| Already there | Missing |
|---|---|
| Raising and lowering words, starting score, both sums, final score, all six emotions, chart and table | Words highlighted in the message; a worked example of the calculation |

Highlighting needs a small backend addition that reports where each word is in the original text. Cleaning changes the text ("I'm" becomes "I am"), and some phrases skip over removed words, so the browser cannot work it out reliably.

### Batch (Phase E)
| Already there | Missing |
|---|---|
| Checks, column choice, 3-row preview, progress, cancel and continue, emotion chart, unsure-only filter, reasons for skipped rows, safe CSV download | Separate filters for Confident, Uncertain and May be reversed; downloadable summary report; larger preview |

### Dashboard and History (Phase F)
| Already there | Missing |
|---|---|
| Counts, confident against unsure, 14-day trend, latest messages, tooltips, empty states, separate sample data | Share of messages per emotion, in percent; date range |
| Emotion filter, unsure-only filter, delete one, clear all with confirmation, limits of 200 and 50 | Search, date sorting, separate status filters, duplicate protection |

A percentage such as "32% of messages were joy" is a count, not a model probability, so it fits your rule if it is labelled "share of messages".

## 7. Recommended order

| Step | Work | Findings | Changes the model file? |
|---|---|---|---|
| 1 | Fix apostrophes, keep message text out of navigation history, speed up batches | M1, S1, P1 | No |
| 2 | Uncertainty: make negation part of the API status, improve the warning, test abstention for neutral text | M2, M4, M5, M8 | No |
| 3 | Analyzer and Explain features | Phases C and D, S2 | No |
| 4 | Batch, Dashboard and History features | Phases E and F, F3 | No |
| 5 | Controlled tests of emoji, stretched words and slang; written scientific report | M6, M7, M9 | Only if a change meets the written rules and you approve it |
| 6 | Main README, automatic tests, licence, reply checks and tidying | R1-R3, R5, F1, F2, F4, B1-B3, S4 | No |
| When labels arrive | Merge labels, set the threshold on 200 messages, evaluate once on the locked 400 | M3 | No |

Notes:
- **Step 1** changes the shared `clean_text` function. Before accepting it, I would show that all training rows and all recorded predictions stay identical.
- **Step 2** changes what the API returns for negated messages, so the website and tests must change with it.
- **Model comparison (B5)** is already done in Phases 2 to 4. Logistic Regression came close but did not beat the SVM reliably. A tuned SVM gained 0.003 Macro F1 with weak evidence (p = 0.23). I recommend keeping the current model.
- **S3:** removing the test files from GitHub would mean rewriting shared history. I recommend leaving them and stating the rule in the main README.

## 8. Not checked

- The original request was cut off in Phase F, after "Keep history local to the browser". Any later requirements are not covered here.
- Known vulnerabilities in packages were not looked up again. The last check, when the frontend was set up, found none in its packages; the Python packages were not checked.
- Whether the GitHub repository is public or private.
- How far the annotators have got, because the sheets are private.

## 9. Progress since this audit

Added later on 25 December 2026. The sections above describe the project as it was before the changes.

| Step | State |
|---|---|
| 1 to 4 | Done. The apostrophe fix (M1) is in `backend/app/text.py`, because `clean_text` has to stay as it was in Phase 3. |
| 5 | Done. No rule met the criteria, so the app was not changed. See the [report](../experiments/step5_informal_text/reports/report.md). |
| 6 | Done: main README (R1), automatic tests (R2), data source (part of R3), reply checks (F1, F2), one alert box (F4), limits on body size and host names (B1, B2), ignored Excel sheets (S4). |
| 6, open | A licence for the code (R3), which the owner has to choose. The API docs page still loads its styling from the internet (B3), as the backend README says. |
| SMS evaluation (M3) | Waiting for the two annotators. |
| Screen reader check (F5) | Not done. It needs a person. |
