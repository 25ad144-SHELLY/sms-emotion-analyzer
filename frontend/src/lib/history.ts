import { type Emotion, EMOTIONS } from '../api/types'
import type { Trust } from './emotions'

// The backend applies these limits. A repeated message or file replaces its older entry there.
export const MAX_MESSAGES = 200
export const MAX_FILES = 50

export interface SavedMessage {
  id: string
  at: number
  receivedAt: number | null
  analyzedAt: number | null
  text: string
  emotion: Emotion
  trust: Trust
  margin: number
}

export type EmotionCounts = Record<Emotion, { count: number; sure: number }>

/** Totals only. The messages in a file are never saved. */
export interface SavedFile {
  id: string
  at: number
  name: string
  skipped: number
  emotions: EmotionCounts
}

export interface SavedHistory {
  saving: boolean
  /** Newest first. */
  messages: SavedMessage[]
  files: SavedFile[]
}

export function countEmotions(items: { emotion: Emotion; trust: Trust }[]): EmotionCounts {
  const counts = Object.fromEntries(EMOTIONS.map((e) => [e, { count: 0, sure: 0 }])) as EmotionCounts
  for (const { emotion, trust } of items) {
    counts[emotion].count++
    if (trust === 'confident') counts[emotion].sure++
  }
  return counts
}
