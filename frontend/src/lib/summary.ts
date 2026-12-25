import { EMOTIONS } from '../api/types'
import { countEmotions, type EmotionCounts, type SavedHistory } from './history'
import { type Range, steps, type Unit, unitFor } from './period'

export type Scope = 'all' | 'messages' | 'files'
/** One bar of the activity chart. `date` is its first day. */
export interface Bucket { date: Date; sure: number; unsure: number }

export function totals(counts: EmotionCounts): { count: number; sure: number } {
  return EMOTIONS.reduce((sum, e) => ({ count: sum.count + counts[e].count, sure: sum.sure + counts[e].sure }), { count: 0, sure: 0 })
}

/** One entry per saved message or file, so that both can be added up the same way. */
function parts(history: SavedHistory, scope: Scope): { at: number; counts: EmotionCounts }[] {
  return [
    ...(scope === 'files' ? [] : history.messages.map((m) => ({ at: m.at, counts: countEmotions([m]) }))),
    ...(scope === 'messages' ? [] : history.files.map((f) => ({ at: f.at, counts: f.emotions }))),
  ]
}

export function emotionMix(history: SavedHistory, scope: Scope): EmotionCounts {
  const sum = countEmotions([])
  for (const { counts } of parts(history, scope)) {
    for (const e of EMOTIONS) {
      sum[e].count += counts[e].count
      sum[e].sure += counts[e].sure
    }
  }
  return sum
}

/** Messages analyzed in each day, week, month or year of a range, in local time, oldest first. Quiet ones are included. */
export function activity(history: SavedHistory, scope: Scope, range: Range): { unit: Unit; buckets: Bucket[] } {
  const unit = unitFor(range)
  const buckets = steps(range, unit).map((date) => ({ date, sure: 0, unsure: 0 }))
  for (const { at, counts } of parts(history, scope)) {
    const bucket = at < range.to.getTime() ? buckets.findLast((b) => b.date.getTime() <= at) : undefined
    if (!bucket) continue
    const { count, sure } = totals(counts)
    bucket.sure += sure
    bucket.unsure += count - sure
  }
  return { unit, buckets }
}
