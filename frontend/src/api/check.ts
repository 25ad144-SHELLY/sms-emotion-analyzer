import { isCount, isRecord } from '../lib/guards'
import { type Account, type BatchResponse, EMOTIONS, type Explanation, type Health, type Imported, type Prediction, type SavedHistory, SIX_EMOTIONS } from './types'

// Checks replies before the pages use them, so a changed backend gives a clear message instead of a crash.
// Fields the website does not know are ignored.

const REASONS = ['no_known_words', 'low_margin', 'possible_negation']
const isString = (v: unknown) => typeof v === 'string'
const isNumber = (v: unknown) => Number.isFinite(v)
const isOneOf = (values: readonly string[]) => (v: unknown) => values.includes(v as string)
const isList = (v: unknown, item: (v: unknown) => boolean) => Array.isArray(v) && v.every(item)
const isEmotion = isOneOf(EMOTIONS)
const hasScores = (v: unknown) => isRecord(v) && SIX_EMOTIONS.every((e) => isNumber(v[e])) && (v.neutral === undefined || isNumber(v.neutral))

const isDate = (v: unknown) => typeof v === 'string' && !Number.isNaN(Date.parse(v))
const isOptionalDate = (v: unknown) => v === undefined || v === null || isDate(v)

export function isPrediction(v: unknown): v is Prediction {
  return isRecord(v) && isEmotion(v.emotion) && isEmotion(v.runner_up) && isOneOf(['confident', 'uncertain'])(v.status)
    && isList(v.uncertainty_reasons, isOneOf(REASONS)) && isList(v.warnings, isOneOf(['possible_negation']))
    && isRecord(v.confidence) && isNumber(v.confidence.margin) && isNumber(v.confidence.threshold) && v.confidence.is_probability === false
    && hasScores(v.scores) && isOptionalDate(v.received_at) && isOptionalDate(v.analyzed_at)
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

export function isAccount(v: unknown): v is Account {
  return isRecord(v) && isString(v.id) && isString(v.full_name) && isString(v.email) && typeof v.save_history === 'boolean'
}

export function isSavedHistory(v: unknown): v is SavedHistory {
  return isRecord(v) && typeof v.saving === 'boolean'
    && isList(v.messages, (m) => isRecord(m) && isString(m.id) && isDate(m.created_at)
      && isOptionalDate(m.received_at) && isOptionalDate(m.analyzed_at)
      && isString(m.text) && isEmotion(m.emotion)
      && isOneOf(['confident', 'uncertain', 'negated'])(m.trust) && isNumber(m.margin))
    && isList(v.files, (f) => {
      if (!isRecord(f) || !isString(f.id) || !isDate(f.created_at) || !isString(f.name) || !isCount(f.skipped)) return false
      const { emotions } = f
      return isRecord(emotions) && EMOTIONS.every((e) => {
        const total = emotions[e]
        if (e === 'neutral' && total === undefined) return true // a backend from before V3, while a new version goes online
        return isRecord(total) && isCount(total.count) && isCount(total.sure)
      })
    })
}

export const isRecordOfSaving = (v: unknown): v is { saved: boolean } => isRecord(v) && typeof v.saved === 'boolean'
export const isImported = (v: unknown): v is Imported => isRecord(v) && isCount(v.messages) && isCount(v.files)

export function isHealth(v: unknown): v is Health {
  return isRecord(v) && isOneOf(['ok', 'unavailable'])(v.status) && typeof v.model_loaded === 'boolean'
    && (v.model === null || isString(v.model)) && (v.features === null || isCount(v.features))
    && (v.emotions === undefined || v.emotions === null || isList(v.emotions, isEmotion))
}
