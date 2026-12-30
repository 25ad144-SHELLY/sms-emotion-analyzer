# EMOTIS V3 SMS annotation guidelines

## Label the sender's expressed emotion

Read the whole message and choose one primary label from the seven fixed
classes. Label what the sender expresses, not what a reader might feel. Do not
infer emotion from the topic alone: a sad subject can be discussed factually.
Use lowercase spellings exactly as shown.

| ID | Label | Use when the sender expresses |
|---:|---|---|
| 0 | `sadness` | Sadness, disappointment or grief. |
| 1 | `joy` | Happiness, excitement or positive celebration. |
| 2 | `love` | Affection, care or romantic/family attachment. |
| 3 | `anger` | Irritation, frustration or hostility. |
| 4 | `fear` | Worry, anxiety or threat-related emotion. |
| 5 | `surprise` | Reaction to an unexpected event or astonishment. |
| 6 | `neutral` | Factual or informational text without a clearly expressed emotion. |

Choose `love` rather than `joy` when the main expression is directed affection
or attachment. Choose `surprise` only when unexpectedness or astonishment is
expressed; use another class if the message clearly expresses a stronger
positive or negative emotion. If multiple emotions are present, select the
clearest primary emotion. If no single label is supported, use `unclear`.

## Neutral versus unclear

- **Neutral** means the message is understandable, but does not clearly express
  an emotion. Examples include a plain schedule update, factual statement, or
  routine question.
- **Unclear** means the message cannot be understood reliably, lacks enough
  context to choose, or has equally plausible competing emotions. It is an
  annotation disposition, not a V3 model class.

Do not use `neutral` merely because the message is short, uses slang, or is
difficult to interpret. Use `unclear` when meaning or the emotional choice is
not sufficiently supported. Unresolved `unclear` rows must not be assigned to
one of the seven training classes by guesswork.

## Independent annotation and adjudication

Two annotators label the same privacy-reviewed messages independently. Each
annotator must submit their own label without seeing the other's labels or
discussing the examples beforehand. Do not use model predictions or
model-generated labels to influence annotation.

Keep both submitted labels unchanged. If they differ, or either annotator
chooses `unclear`, leave `final_label` blank and mark that `message_id` for
adjudication in the controlled adjudication log. A designated adjudicator
reviews the message and both labels, records the decision and rationale, and
then the approved final class can be entered in `final_label`. Never silently
prefer one annotator's label. If adjudication cannot resolve the case, retain
it as unresolved and exclude it from supervised seven-class training.

If both annotators agree on one of the seven classes, copy that class into
`final_label`. If both agree on `unclear`, keep the row out of supervised
seven-class training unless a separately approved policy resolves it.

## Privacy and handling

Do not submit or retain messages containing unredacted private identifying
information. This includes:

- Personal names or usernames that identify a person.
- Phone numbers.
- Home, work, or other specific addresses and location details.
- One-time passwords (OTPs), verification codes, passwords, or account
  credentials.
- Account, payment, government ID, or other private identifying information.

Remove or consistently redact such information before annotation and storage,
without changing the emotional meaning. If it cannot be safely redacted,
exclude the message and follow the project's controlled removal procedure.
Keep source files and annotation records access controlled; do not share
message text outside the approved project team.

## Source and permission

Every row's `source` must identify a documented source/provenance record.
Before annotation or model use, verify and record source origin, acquisition
method/date, applicable license and terms, and permission or consent covering
collection, annotation, storage, training, evaluation, and any planned
redistribution. Public availability alone does not establish permission.
Do not use data with unknown provenance or incompatible terms.
