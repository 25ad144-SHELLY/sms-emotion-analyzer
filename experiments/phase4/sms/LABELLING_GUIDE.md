# SMS emotion labelling guide

Two people label the same messages **independently**. Please don't discuss messages or use AI tools until both sheets are done.

These are real, informal messages, mostly from Singapore and South Asia. Sexually explicit messages were removed, but
some swearing and sad topics remain. Labellers should be adults and may stop at any time. Please don't share the messages.

`<NAME>`, `<NUMBER>`, `<#>` and similar tags replace private details. Ignore them.

For each row of your sheet, fill in `label` with exactly one value. `note` is optional.

| Label | Use when the sender mainly expresses | Example |
|---|---|---|
| sadness | Sadness, disappointment, loneliness, regret | "Can't believe he's gone" |
| joy | Happiness, excitement, pride, relief, gratitude | "We got the flat!!" |
| love | Affection or tenderness for someone | "Miss you, sleep well my darling" |
| anger | Anger, irritation, frustration, blame | "You forgot AGAIN?" |
| fear | Fear, worry, nervousness | "I'm dreading the results tomorrow" |
| surprise | Astonishment, without clearly being happy or upset | "Wait, she's how old?!" |
| neutral | No clear emotion: plans, facts, questions, small talk | "Meeting moved to 5" |
| unclear | You can't understand it, or can't choose between two emotions | |

## Rules
1. Label what the **sender** expresses, not how you would feel reading it.
2. Read the whole message. "Not happy" is not joy.
3. Use emoji and emoticons as evidence, but the words matter too. 😭 can mean crying or laughing.
4. A polite "thanks" or "love, Sam" is neutral unless the message shows real feeling.
5. Joy or love? Choose love only when affection is directed at someone.
6. Two emotions? Choose the stronger one; if they are equal, use `unclear`.
7. Don't guess in order to avoid `neutral`. Most messages may be neutral.
8. Local slang you don't know? Use `unclear` rather than guessing.
9. If a message still contains a real name, phone number or address, write `personal` in `note`; it will be removed.

Save the sheet as CSV under the same name. Don't change the `id` or `text` columns.
