import { EMOTIONS } from '../api/types'
import { countEmotions, type EmotionCounts, type SavedHistory } from './history'

export type Scope = 'all' | 'messages' | 'files'
export interface Day { date: Date; sure: number; unsure: number }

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

/** Messages analyzed on each of the last days, in local time, oldest first. Quiet days are included. */
export function activity(history: SavedHistory, scope: Scope, days: number, now = new Date()): Day[] {
  const list = Array.from({ length: days }, (_, i) => ({
    date: new Date(now.getFullYear(), now.getMonth(), now.getDate() - (days - 1 - i)), sure: 0, unsure: 0,
  }))
  const byDate = new Map(list.map((d) => [d.date.toDateString(), d]))
  for (const { at, counts } of parts(history, scope)) {
    const day = byDate.get(new Date(at).toDateString())
    if (!day) continue
    const { count, sure } = totals(counts)
    day.sure += sure
    day.unsure += count - sure
  }
  return list
}
