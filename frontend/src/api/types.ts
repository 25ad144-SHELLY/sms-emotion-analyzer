// Mirrors backend/app/schemas.py.
export const EMOTIONS = ['sadness', 'joy', 'love', 'anger', 'fear', 'surprise'] as const
export type Emotion = (typeof EMOTIONS)[number]

export const MAX_TEXT_CHARS = 2000
export const MAX_BATCH = 100

export interface Prediction {
  emotion: Emotion
  runner_up: Emotion
  status: 'confident' | 'uncertain'
  uncertainty_reasons: ('no_known_words' | 'low_margin' | 'possible_negation')[]
  warnings: 'possible_negation'[]
  confidence: { margin: number; threshold: number; is_probability: false }
  scores: Record<Emotion, number>
}

export interface BatchResponse {
  count: number
  results: (Prediction & { index: number })[]
}

export interface Term {
  term: string
  tfidf: number
  contributions: Record<Emotion, number>
}

export interface MessagePart {
  text: string
  terms: string[]
}

export interface Explanation extends Prediction {
  model_input: string
  message_parts: MessagePart[]
  intercepts: Record<Emotion, number>
  terms: Term[]
  omitted_terms: number
  omitted_contributions: Record<Emotion, number>
  unknown_tokens: string[]
}

export interface Account {
  id: string
  full_name: string
  email: string
  save_history: boolean
}

export interface SavedMessage {
  id: string
  created_at: string
  text: string
  emotion: Emotion
  trust: 'confident' | 'uncertain' | 'negated'
  margin: number
}

export interface EmotionTotal {
  count: number
  sure: number
}

export interface EmotionTotals {
  sadness: EmotionTotal
  joy: EmotionTotal
  love: EmotionTotal
  anger: EmotionTotal
  fear: EmotionTotal
  surprise: EmotionTotal
}

export interface SavedFile {
  id: string
  created_at: string
  name: string
  skipped: number
  emotions: EmotionTotals
}

export interface SavedHistory {
  saving: boolean
  messages: SavedMessage[]
  files: SavedFile[]
}

export interface Imported {
  messages: number
  files: number
}

export interface Health {
  status: 'ok' | 'unavailable'
  model_loaded: boolean
  model: string | null
  features: number | null
}
