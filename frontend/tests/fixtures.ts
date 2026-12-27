import type { Account, Health, Prediction } from '../src/api/types'

export const happy: Prediction = {
  emotion: 'joy', runner_up: 'anger', status: 'confident', uncertainty_reasons: [], warnings: [],
  confidence: { margin: 1.5692, threshold: 0.648, is_probability: false },
  scores: { sadness: -1.1489, joy: 0.6881, love: -1.3689, anger: -0.8811, fear: -1.5329, surprise: -1.4426 },
}
export const negated: Prediction = {
  ...happy, status: 'uncertain', uncertainty_reasons: ['possible_negation'], warnings: ['possible_negation'],
}
export const close: Prediction = {
  ...happy, status: 'uncertain', uncertainty_reasons: ['low_margin'], confidence: { ...happy.confidence, margin: 0.45 },
}
export const unknown: Prediction = {
  ...close, uncertainty_reasons: ['no_known_words', 'low_margin'], confidence: { ...happy.confidence, margin: 0.198 },
}
export const healthy: Health = { status: 'ok', model_loaded: true, model: 'Linear SVM v2', features: 256319 }

export const ana: Account = { id: 'a1', full_name: 'Ana Example', email: 'ana@example.com', save_history: true }
export const ben: Account = { id: 'b2', full_name: 'Ben Example', email: 'ben@example.com', save_history: true }

export const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
