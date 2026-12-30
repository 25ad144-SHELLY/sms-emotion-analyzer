import type { Explanation, Prediction } from '../api/types'
import { type Breakdown, breakdown, type Contribution } from './contributions'
import { choiceNote, doubts, EMOTION_VIEW, listedEmotions, scoredEmotions, type Trust, TRUST_VIEW, TRUSTS, trustOf } from './emotions'
import { formatContribution, formatScore, formatShare } from './text'

export interface ReportInput {
  name: string
  column: string
  sample: boolean
  /** All rows with something in them, including skipped ones. */
  rowCount: number
  predictions: Prediction[]
  skipped: { row: number; reason: string }[]
  at: Date
}

const ENTITIES: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
/** File and column names come from outside, so they must never be read as HTML. */
const escape = (text: string) => text.replace(/[&<>"']/g, (c) => ENTITIES[c]!)
const n = (value: number) => value.toLocaleString('en')
const dateTime = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeStyle: 'short' })
/** With seconds and the time zone, because the report may be read somewhere else. */
const exactTime = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeStyle: 'long' })

const table = (caption: string, heads: string[], rows: string[][]) => `
<h2>${caption}</h2>
<table><thead><tr>${heads.map((h) => `<th scope="col">${h}</th>`).join('')}</tr></thead>
<tbody>${rows.map(([first, ...rest]) => `<tr><th scope="row">${first}</th>${rest.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('\n')}</tbody></table>`

const page = (title: string, body: string) => `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>${title}</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;color:#14261f;background:#fff;max-width:46rem;margin:2.5rem auto;padding:0 1.25rem}
h1{font-size:1.6rem;margin:0;overflow-wrap:anywhere}h2{font-size:1.05rem;margin:2rem 0 .5rem}p{margin:.4rem 0}
.note{color:#566a5f}table{border-collapse:collapse;width:100%}thead{border-bottom:2px solid #cddad1}
th,td{padding:.4rem .5rem;text-align:right;border-bottom:1px solid #e4ede6;font-variant-numeric:tabular-nums}
th:first-child{text-align:left;min-width:6rem;overflow-wrap:anywhere}.reason{text-align:left}tbody th{font-weight:500}tr{break-inside:avoid}
blockquote{margin:1rem 0;padding:.2rem 0 .2rem 1rem;border-left:3px solid #cddad1;font-size:1.15rem;line-height:2;white-space:pre-wrap;overflow-wrap:anywhere}
mark{color:inherit;background:none;text-decoration:underline 2px;text-underline-offset:4px}
.up{text-decoration-color:#0f7a4f;font-weight:600}.down{text-decoration-color:#b4531a;text-decoration-style:dashed}
</style></head><body>
${body}
</body></html>
`

/** A page that can be opened, printed or shared. It holds totals and row numbers, never the messages. */
export function buildReport({ name, column, sample, rowCount, predictions, skipped, at }: ReportInput): string {
  const total = predictions.length
  const found = predictions.map((p) => ({ emotion: p.emotion, trust: trustOf(p) }))
  const by = (trust: Trust) => found.filter((f) => f.trust === trust)
  const waiting = rowCount - total - skipped.length
  const rows = [['Rows with content', n(rowCount)], ['Analyzed', n(total)], ['Skipped', n(skipped.length)]]
  if (waiting > 0) rows.push(['Not analyzed', n(waiting)])
  const known = listedEmotions(predictions.some((p) => p.scores.neutral !== undefined))
  const emotions = known.map((e) => ({ e, all: found.filter((f) => f.emotion === e) })).sort((a, b) => b.all.length - a.all.length)

  return page(`EMOTIS summary: ${escape(name)}`, `<h1>${escape(name)}</h1>
<p class="note">EMOTIS summary, ${dateTime.format(at)}. Message column: ${escape(column)}.</p>
${sample ? '<p><strong>Sample data.</strong> These are the made-up messages built into EMOTIS.</p>' : ''}
${waiting > 0 ? `<p><strong>Not finished.</strong> ${n(waiting)} ${waiting === 1 ? 'row has' : 'rows have'} no result, so the totals can still change.</p>` : ''}
${table('Rows', ['', 'Rows'], rows)}
${table('Emotions', ['Emotion', 'Messages', 'Share', ...TRUSTS.map((t) => TRUST_VIEW[t].badge)], emotions.map(({ e, all }) => [
    EMOTION_VIEW[e].label, n(all.length), formatShare(all.length, total), ...TRUSTS.map((t) => n(all.filter((f) => f.trust === t).length))]))}
${table('Confidence status', ['Status', 'Messages', 'Share'], TRUSTS.map((t) => [TRUST_VIEW[t].badge, n(by(t).length), formatShare(by(t).length, total)]))}
<p class="note">Uncertain: the model could not choose clearly. May be reversed: a key word may be negated, as in “not happy”.</p>
${skipped.length ? table('Skipped rows', ['Row', 'Reason'], skipped.map((s) => [n(s.row), escape(s.reason)])).replaceAll('<td>', '<td class="reason">').replace('<th scope="col">Reason', '<th scope="col" class="reason">Reason') : '<h2>Skipped rows</h2><p>None.</p>'}
<h2>How to read this</h2>
<p>Shares are parts of the analyzed messages, rounded. They are not probabilities, and “Confident” does not mean correct.</p>
<p>The model ${choiceNote(known)}, and it ignores emoji. Its accuracy on real SMS messages has not been measured.</p>`)
}

/** "“happy” (+0.82), “so” (+0.10) and “glad” (+0.05)" */
function quoted(list: Contribution[]): string {
  const words = list.map((c) => `“${escape(c.term)}” (${formatContribution(c.value)})`)
  return words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words.at(-1)}`
}

/** Says in words what the numbers below it show. Every number comes from the backend. */
function reasoning(data: Explanation, parts: Breakdown): string {
  const [winner, second] = [data.emotion, data.runner_up].map((e) => EMOTION_VIEW[e].label.toLowerCase())
  const { margin, threshold } = data.confidence
  const words = parts.raises.length > 0
    ? `The model chose <strong>${winner}</strong>. What raised its score most: ${quoted(parts.raises.slice(0, 3))}.`
    : `The model chose <strong>${winner}</strong>, but no listed word raised its score.`
  const against = parts.lowers.length > 0 ? ` What lowered it most: ${quoted(parts.lowers.slice(0, 2))}.` : ''
  return `<p>${words}${against}</p>
<p>The final ${winner} score is ${formatScore(parts.final)}, ahead of ${second} by ${formatScore(margin)}. A lead under ${formatScore(threshold)} counts as uncertain.</p>`
}

/** Marks the words that moved the winner's score, as on the Explain page. */
function marked(data: Explanation, parts: Breakdown): string {
  const values = new Map([...parts.raises, ...parts.lowers].map((c) => [c.term, c.value]))
  return data.message_parts.map(({ text, terms }) => {
    const used = terms.filter((t) => values.has(t))
    if (used.length === 0) return escape(text)
    const effect = used.reduce((total, t) => total + values.get(t)!, 0)
    return `<mark class="${effect > 0 ? 'up' : 'down'}">${escape(text)}</mark>`
  }).join('')
}

/** One message, its emotion and why the model chose it. Unlike the summary, it contains the message. */
export function buildExplanationReport(data: Explanation, at: Date): string {
  const parts = breakdown(data, data.emotion)
  const { label } = EMOTION_VIEW[data.emotion]
  const name = label.toLowerCase()
  const known = scoredEmotions(data.scores)
  const unknown = [...new Set(data.unknown_tokens)]
  const time = (value: string | null) => (value ? exactTime.format(Date.parse(value)) : 'Not recorded')
  const words = (title: string, list: Contribution[]) => (list.length === 0 ? '' : table(title, ['Word', 'Contribution'],
    list.map((c) => [escape(c.term), formatContribution(c.value)])))
  const sums = [['Starting score, the same for every message', parts.start], ['Words that raise it', parts.raisedBy],
    ['Words that lower it', parts.loweredBy], ...(data.omitted_terms > 0 ? [[`${n(data.omitted_terms)} more, not listed`, parts.omitted]] : []),
    ['Final score', parts.final]] as [string, number][]

  return page(`EMOTIS explanation: ${label}`, `<h1>${label}</h1>
<p class="note">EMOTIS explanation of one message. Status: ${TRUST_VIEW[trustOf(data)].badge}.</p>
<blockquote>${marked(data, parts)}</blockquote>
<p class="note">Solid underline: raises the ${name} score. Dashed underline: lowers it.</p>
${table('Times', ['', 'Time'], [['Message received', time(data.received_at)], ['Analysis finished', time(data.analyzed_at)], ['Report created', exactTime.format(at)]])}
<h2>Why ${name}?</h2>
${reasoning(data, parts)}
${doubts(data).map((d) => `<p><strong>${d.title}.</strong> ${d.detail}</p>`).join('\n')}
${table('Score for each emotion', ['Emotion', 'Score'], known.map((e) => ({ e, score: data.scores[e]! })).sort((a, b) => b.score - a.score)
    .map(({ e, score }) => [EMOTION_VIEW[e].label, formatScore(score)]))}
${table(`How the ${name} score adds up`, ['', 'Points'], sums.map(([what, value]) => [what, formatContribution(value)]))}
${words(`Words that raise the ${name} score`, parts.raises)}
${words(`Words that lower the ${name} score`, parts.lowers)}
<h2>Words the model does not know</h2>
<p>${unknown.length > 0 ? unknown.map(escape).join(', ') : 'None.'}</p>
<h2>How to read this</h2>
<p>This shows how the model calculated its answer, not whether the answer is right. Scores are not probabilities.</p>
<p>The model ${choiceNote(known)}, and it ignores emoji. Its accuracy on real SMS messages has not been measured.</p>`)
}
