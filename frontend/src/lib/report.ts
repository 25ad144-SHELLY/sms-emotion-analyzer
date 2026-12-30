import type { Prediction } from '../api/types'
import { choiceNote, EMOTION_VIEW, listedEmotions, type Trust, TRUST_VIEW, TRUSTS, trustOf } from './emotions'
import { formatShare } from './text'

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

const table = (caption: string, heads: string[], rows: string[][]) => `
<h2>${caption}</h2>
<table><thead><tr>${heads.map((h) => `<th scope="col">${h}</th>`).join('')}</tr></thead>
<tbody>${rows.map(([first, ...rest]) => `<tr><th scope="row">${first}</th>${rest.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('\n')}</tbody></table>`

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

  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>EMOTIS summary: ${escape(name)}</title>
<style>
body{font:15px/1.5 system-ui,sans-serif;color:#14261f;background:#fff;max-width:46rem;margin:2.5rem auto;padding:0 1.25rem}
h1{font-size:1.6rem;margin:0;overflow-wrap:anywhere}h2{font-size:1.05rem;margin:2rem 0 .5rem}p{margin:.4rem 0}
.note{color:#566a5f}table{border-collapse:collapse;width:100%}thead{border-bottom:2px solid #cddad1}
th,td{padding:.4rem .5rem;text-align:right;border-bottom:1px solid #e4ede6;font-variant-numeric:tabular-nums}
th:first-child{text-align:left}.reason{text-align:left}tbody th{font-weight:500}tr{break-inside:avoid}
</style></head><body>
<h1>${escape(name)}</h1>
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
<p>The model ${choiceNote(known)}, and it ignores emoji. Its accuracy on real SMS messages has not been measured.</p>
</body></html>
`
}
