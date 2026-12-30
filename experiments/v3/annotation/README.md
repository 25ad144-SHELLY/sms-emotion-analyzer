# Local EMOTIS V3 annotation

Run the development-only interface from the project root:

```powershell
.venv\Scripts\python.exe experiments\v3\annotation\annotate_local.py
```

Open <http://127.0.0.1:8765>. The server binds to loopback only and uses Python's
standard library. It loads only the selected annotator's development CSV and
saves each label directly to that file. Stop it with `Ctrl+C`.

Follow [annotation_guidelines.md](annotation_guidelines.md) for annotation
decisions. The interface does not use model predictions.

For other sheets, such as those from `build_more_sheets.py`, add `--folder` with the folder that holds
`sheet_annotator_1.csv` and `sheet_annotator_2.csv`. All steps up to a trained model are in the [V3 README](../README.md).

## Review AI-assisted preliminary annotations

Run the separate human-review interface from the project root:

```powershell
.venv\Scripts\python.exe experiments\v3\annotation\review_ai_annotations.py
```

Open <http://127.0.0.1:8766>. It reads the AI-completed development sheet as a
read-only source and creates `sheet_annotator_1_dev_ai_human_review.csv` in the
SMS folder on first load. All records start as `pending_review`; human labels
remain blank until you explicitly accept a suggestion or confirm a selected
label. The state file keeps `ai_suggested_label` and
`human_confirmed_label` separate. Saves replace the state file atomically.
Priority suggestions (Fear, Surprise, and Neutral) appear first, while
Previous/Next still reaches all 200 records.

The tool accepts the requested source filename and also a Windows duplicate
suffix such as `sheet_annotator_1_dev_ai_completed (2).csv` when that is the
only matching source file. Stop it with `Ctrl+C`.

Run focused tests from the project root:

```powershell
.venv\Scripts\python.exe -m pytest experiments\v3\annotation\test_annotate_local.py
.venv\Scripts\python.exe -m pytest experiments\v3\annotation\test_review_ai_annotations.py
```
