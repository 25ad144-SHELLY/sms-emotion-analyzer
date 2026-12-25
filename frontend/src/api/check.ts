import { isCount, isRecord } from '../lib/guards'
import { type BatchResponse, EMOTIONS, type Explanation, type Health, type Prediction } from './types'

// Checks replies before the pages use them, so a changed backend gives a clear message instead of a crash.
// Fields the website does not know are ignored.

const REASONS = ['no_known_words', 'low_margin', 'possible_negation']
const isString = (v: unknown) => typeof v === 'string'
const isNumber = (v: unknown) => Number.isFinite(v)
const isOneOf = (values: readonly string[]) => (v: unknown) => values.includes(v as string)
const isList = (v: unknown, item: (v: unknown) => boolean) => Array.isArray(v) && v.every(item)
const isEmotion = isOneOf(EMOTIONS)
const hasScores = (v: unknown) => isRecord(v) && EMOTIONS.every((e) => isNumber(v[e]))

export function isPrediction(v: unknown): v is Prediction {
  return isRecord(v) && isEmotion(v.emotion) && isEmotion(v.runner_up) && isOneOf(['confident', 'uncertain'])(v.status)
    && isList(v.uncertainty_reasons, isOneOf(REASONS)) && isList(v.warnings, isOneOf(['possible_negation']))
    && isRecord(v.confidence) && isNumber(v.confidence.margin) && isNumber(v.confidence.threshold) && v.confidence.is_probability === false
    && hasScores(v.scores)
}

export function isBatchResponse(v: unknown): v is BatchResponse {
  return isRecord(v) && isCount(v.count) && isList(v.results, (r) => isPrediction(r) && isCount((r as { index?: unknown }).index))
}

export function isExplanation(v: unknown): v is Explanation {
  if (!isPrediction(v)) return false
  const e: Record<string, unknown> = { ...v }
  return isString(e.model_input) && hasScores(e.intercepts) && isCount(e.omitted_terms) && hasScores(e.omitted_contributions)
    && isList(e.unknown_tokens, isString)
    && isList(e.message_parts, (p) => isRecord(p) && isString(p.text) && isList(p.terms, isString))
    && isList(e.terms, (t) => isRecord(t) && isString(t.term) && isNumber(t.tfidf) && hasScores(t.contributions))
}

export function isHealth(v: unknown): v is Health {
  return isRecord(v) && isOneOf(['ok', 'unavailable'])(v.status) && typeof v.model_loaded === 'boolean'
    && (v.model === null || isString(v.model)) && (v.features === null || isCount(v.features))
}
