import { type Emotion, SIX_EMOTIONS } from '../api/types'
import type { Trust } from './emotions'
import { countEmotions, type SavedHistory } from './history'

// Made-up messages with V2's real answers, so neutral does not appear. The dates and file totals are invented.
const MESSAGES: [daysAgo: number, text: string, emotion: Emotion, trust: Trust, margin: number][] = [
  [0, "You forgot again and I'm furious", 'anger', 'confident', 1.87],
  [0, "I'm not happy about this", 'joy', 'negated', 1.57],
  [1, 'Thank you for a wonderful evening', 'joy', 'confident', 1.73],
  [1, 'Meeting moved to 5pm tomorrow', 'sadness', 'uncertain', 0.14],
  [2, 'Wow, I was amazed by the surprise party', 'surprise', 'confident', 2.62],
  [4, "I'm really scared about the results", 'fear', 'confident', 2.51],
  [5, 'I feel so lonely tonight', 'sadness', 'confident', 1.95],
  [8, 'I feel nervous but excited about tomorrow', 'fear', 'confident', 2.76],
]
// Counts and confident counts, in the order sadness, joy, love, anger, fear, surprise.
const FILES: [daysAgo: number, name: string, skipped: number, counts: number[], sure: number[]][] = [
  [1, 'sample-week-3.csv', 1, [9, 14, 4, 6, 5, 2], [6, 9, 3, 5, 4, 1]],
  [3, 'sample-week-2.csv', 0, [7, 11, 5, 3, 4, 2], [5, 7, 4, 2, 3, 2]],
  [6, 'sample-replies.csv', 2, [5, 8, 2, 4, 2, 1], [3, 6, 1, 3, 2, 1]],
  [10, 'sample-week-1.csv', 0, [6, 12, 3, 5, 3, 1], [4, 8, 2, 4, 2, 1]],
]

/** For previews only. Never saved, and always shown with a "Sample data" label. */
export function sampleHistory(now = new Date()): SavedHistory {
  const day = (daysAgo: number, hour: number) =>
    Math.min(now.getTime(), new Date(now.getFullYear(), now.getMonth(), now.getDate() - daysAgo, hour).getTime())
  return {
    saving: true,
    messages: MESSAGES.map(([ago, text, emotion, trust, margin], i) => ({
      id: `sample-${i}`, at: day(ago, 9), receivedAt: null, analyzedAt: null, text, emotion, trust, margin,
    })),
    files: FILES.map(([ago, name, skipped, counts, sure], i) => {
      const emotions = countEmotions([])
      SIX_EMOTIONS.forEach((e, n) => { emotions[e] = { count: counts[n]!, sure: sure[n]! } })
      return { id: `sample-file-${i}`, at: day(ago, 9), name, skipped, emotions }
    }),
  }
}
