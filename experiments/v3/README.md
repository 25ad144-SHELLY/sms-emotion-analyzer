# EMOTIS V3: seven emotions, including neutral

**Status on 30 December 2026: V3 has not been trained.** The code is ready, but there is no dataset that satisfies
[PROTOCOL.md](PROTOCOL.md), so there are no accuracy numbers either. The website keeps using V2.

## What is missing
| Needed by the protocol | Now |
|---|---|
| Two people label every message independently, without seeing AI suggestions | Annotator 1: 1 of 200. Annotator 2: 0 of 200 |
| Disagreements and `unclear` are adjudicated, with a rationale | Cannot start before that |
| Enough messages of every emotion in train, validation and test | 200 messages, too few whatever their labels are |
| A provenance record for each source | Not written |

The AI-assisted review (`sheet_annotator_1_dev_ai_human_review.csv`, 200 messages) does not fill any of these gaps. One person
saw the AI's suggestion before each decision, and all 200 decisions equal the suggestion. **That person cannot be an
independent annotator of the same 200 messages**, because the guidelines forbid seeing model labels first.

### How many messages
`dataset.py` asks for at least 50 messages of each emotion in train, and 20 each in validation and test. PROTOCOL.md sets no
number; the project owner confirmed this floor on 30 December 2026, before labelling. It is a minimum, not a target. The rarest emotion decides the total. In the
AI-assisted review, 4 of 200 were surprise. The splits are 70/15/15, so 20 messages in validation take about **134 settled
messages** of an emotion in total. If 2% are surprise, that is about 6,700 messages labelled by both people. With so few examples
the true share could be from about 0.5% to 5%, which gives 2,700 to 27,000. Label a first batch and estimate again.

**The NUS corpus cannot supply this under the current rules.** Counted on 30 December 2026 with the exact file in
[SOURCE.md](../phase4/sms/SOURCE.md), which is a [public download](https://github.com/kite1988/nus-sms-corpus):

| At most per sender | Left | Left if senders of locked messages were allowed |
|---:|---:|---:|
| 30 | 206 | 1,532 |
| 100 | 367 | 4,080 |
| no limit | 742 | 17,887 |

The locked messages are by 113 of the 140 adult contributors, and all their other messages are left out. Even perfectly balanced,
seven emotions need 938 messages. Of the 742, only 26 have an emotional cue word, and most are by two people who largely write in
other languages. So no batch was made. There are two ways on, and the project owner has to choose:

- **Collect new messages** from people who agree to this use, with an anonymous number per sender. This keeps every rule.
  `build_more_sheets.py` only reads the NUS file so far, so it would need a small addition.
- **Allow other messages by senders of locked messages**, never the locked ones or near-copies. The locked messages could then
  no longer show how V3 does on people it has not seen. V3's own test split still could.

## Steps
Run everything from the repository root.

1. **Get more messages.** First settle the choice above. Download the corpus described in [SOURCE.md](../phase4/sms/SOURCE.md) and make two blank sheets. The
   600 Phase 4 messages, earlier batches, near-duplicates of both, and all senders of locked messages are left out. For more
   messages later, use `batch2` and so on.
   ```powershell
   .venv\Scripts\python.exe experiments\v3\annotation\build_more_sheets.py CORPUS.xml experiments\v3\data\batch1 --count 3000
   ```
2. **Read them for private details** before anyone else gets them. The filters miss some names. During labelling, `personal` in
   the `note` column removes a message.
3. **Label.** Two people follow the [guidelines](annotation/annotation_guidelines.md) and do not talk about the messages or use
   AI until both are done. Give each person only their own sheet, because the tool opens every sheet in the folder. Keep
   `groups.csv` and `dev_groups.csv` to yourself.
   ```powershell
   .venv\Scripts\python.exe experiments\v3\annotation\annotate_local.py --folder experiments\v3\data\batch1
   ```
4. **Check and adjudicate.** The report lists agreement, Cohen's kappa and the ids that need a decision. Record those in
   `adjudication.csv` in the batch folder, with the columns `id,annotator_1,annotator_2,final_label,rationale`.
   ```powershell
   .venv\Scripts\python.exe experiments\v3\annotation\validate_annotations.py --annotator-1 experiments\v3\data\batch1\sheet_annotator_1.csv --annotator-2 experiments\v3\data\batch1\sheet_annotator_2.csv --adjudication experiments\v3\data\batch1\adjudication.csv
   ```
5. **Write `data/provenance.json`.** Only state what is true; the checks rely on it.
   ```json
   {
     "annotators": {
       "annotator_1": {"independent": true, "ai_assisted": false},
       "annotator_2": {"independent": true, "ai_assisted": false}
     },
     "sources": {
       "nus-sms-2015": {
         "citation": "...", "acquired": "...", "method": "...", "permission": "...", "license": "CC BY 4.0",
         "sender_groups": "recorded", "permitted_uses": ["annotation", "storage", "training", "evaluation"]
       }
     }
   }
   ```
6. **Build the dataset** from all finished batches, named one after the other. This applies the labels, removes copies and assigns the splits. It never fills in a missing label.
   ```powershell
   .venv\Scripts\python.exe experiments\v3\pipeline.py build experiments\v3\data\batch1 --source nus-sms-2015
   ```
7. **Train, then evaluate once.** `train` fits on the training messages and chooses the settings and the uncertainty threshold on
   validation. `evaluate` uses the test split and refuses a second time. The result is `run/report.md`: macro and weighted F1,
   precision, recall and support for each emotion, the confusion matrix, and the limits from class imbalance.
   ```powershell
   .venv\Scripts\python.exe experiments\v3\pipeline.py train
   ```
   ```powershell
   .venv\Scripts\python.exe experiments\v3\pipeline.py evaluate
   ```
8. **Release.** This copies the model to `models/v3` and prints its SHA-256 values and threshold. Put them in
   `backend/app/config.py`. Until then the backend refuses `EMOTIS_MODEL=v3`.
   ```powershell
   .venv\Scripts\python.exe experiments\v3\pipeline.py release
   ```
9. **Try it with `EMOTIS_MODEL=v3`.** If the results are good enough, make V3 the default in `Settings.model`. That also needs a
   new `frontend/tests/explain-replies.json` and a look at the messages in `sampleHistory.ts`, which hold V2's answers.

## What the checks refuse
`pipeline.py check` names message ids, never texts. Among other things it refuses:

- labels that the two annotators or the adjudication log do not support, and annotators not declared independent and without AI
- `unclear` turned into an emotion without an adjudication record
- the 400 locked messages, by our id or the corpus id (it reads only ids), and any dataset while the list of them is missing
- the same or nearly the same text, or the same sender, in more than one split
- sources without a complete provenance record

Tests: `.venv\Scripts\python.exe -m pytest experiments/v3`. They train on made-up messages in a temporary folder, so their
results say nothing about V3.
