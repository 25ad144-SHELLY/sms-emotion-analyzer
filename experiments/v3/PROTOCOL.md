# EMOTIS V3 dataset preparation protocol

## Purpose and scope

This directory is for preparing a new SMS emotion dataset for a separate V3
model. V3 has seven mutually exclusive labels. This protocol does not authorize
using any existing V1 or V2 data or artifacts, modifying the application or
database, or training a model.

Do not add fabricated, templated, or model-generated messages as training data.
Only messages with documented provenance and permission for the intended use
may be included.

## Fixed class IDs

| ID | Label |
|---:|---|
| 0 | sadness |
| 1 | joy |
| 2 | love |
| 3 | anger |
| 4 | fear |
| 5 | surprise |
| 6 | neutral |

These IDs and lowercase label spellings are defined in `labels.py`. Do not
reassign IDs between dataset versions. `unclear` is an annotation disposition,
not an eighth model class.

## Dataset row format

`data/dataset_template.csv` contains the required columns:

`message_id,message,source,annotator_1,annotator_2,final_label,split`

- `message_id`: stable, non-identifying row key; do not encode personal data.
- `message`: privacy-reviewed message text. Do not retain source text that
  contains unredacted identifying information.
- `source`: stable source/dataset identifier. Its provenance record must
  document the citation or origin, acquisition date/method, permissions, and
  applicable license or terms.
- `annotator_1`, `annotator_2`: independent labels using the seven fixed
  spellings, or `unclear` when the message cannot be reliably classified.
- `final_label`: blank until agreement or adjudication is complete. For
  disagreement, keep it blank and track that `message_id` in a controlled
  adjudication log; never silently copy one annotator's answer.
- `split`: one of `train`, `validation`, or `test`, assigned only after labels
  and duplicate/group checks. Leave blank while pending.

The CSV is a header-only template. Do not add example or synthetic records.
Raw and annotated SMS files may contain sensitive text; keep them access
controlled and out of public version control unless permission explicitly
allows distribution.

## Annotation procedure

1. Provide both annotators the same version of the guidelines and the same
   privacy-reviewed message set.
2. Annotators label every message independently. They must not see the other
   annotator's labels, discuss individual examples, or use model suggestions
   before submitting their independent labels.
3. Use the sender's expressed emotion in the full message, not the emotion a
   reader might feel. Select one primary class only when the evidence supports
   it.
4. If either annotator selects `unclear`, or the two labels differ, leave
   `final_label` blank and send the row for documented adjudication. Record the
   final decision and rationale in the controlled adjudication record; then
   place the agreed/adjudicated class in `final_label`.
5. Do not train on unresolved rows. Exclude `unclear` rows from supervised
   seven-class training unless a separately approved policy resolves them.
6. Preserve annotator labels and adjudication history. Never overwrite the
   independent judgments with the adjudicated label.

## Provenance, permission, and licensing

Before collecting or importing a source, record who supplied it, where and
when it was obtained, the source citation or URL when applicable, the method
of collection, consent or other permission for this use, and the governing
license/terms. Confirm that the permission covers annotation, model training,
evaluation, storage, and any planned redistribution. A publicly accessible
message is not automatically licensed for these uses.

Do not include a source if its provenance is unknown, its terms prohibit the
planned use, or required permission has not been obtained. Keep source
documentation with the dataset release, but do not put names, phone numbers,
addresses, account identifiers, or other private information in provenance
fields.

## Data quality and split safety

- Validate that every final supervised label is one of the seven fixed labels.
- Keep unresolved or `unclear` labels out of the supervised seven-class set.
- Detect exact and normalized duplicate messages before splitting. Resolve
  conflicting labels through adjudication or exclude the conflicting group.
- Where a sender/contributor grouping is available and permitted, keep each
  person in only one split. Never let duplicate or near-duplicate message
  groups cross splits.
- Assign train, validation, and test splits only after deduplication and
  adjudication. Stratify by class where counts allow, and report actual counts
  and limitations. Do not use the test split for feature, threshold, or model
  selection.
- Fit any learned preprocessing or vectorizer on training messages only.
- Record dataset version, source versions, filtering decisions, split seed,
  grouping/deduplication method, and file hashes in a provenance report.

Do not access, modify, or overwrite V1/V2 datasets or model artifacts while
preparing V3 data.
