import { Angry, CircleMinus, CloudRain, Heart, type LucideIcon, ShieldAlert, Sparkles, Sun } from 'lucide-react'
import { type Emotion, EMOTIONS, type Prediction, type Scores, SIX_EMOTIONS } from '../api/types'

// Neighbouring colours were checked for colour-blind separation on the panel background, but seven colours
// can never all be told apart, so always show the emotion's name beside its colour.
export const EMOTION_VIEW: Record<Emotion, { label: string; color: string; icon: LucideIcon }> = {
  sadness: { label: 'Sadness', color: '#2a78d6', icon: CloudRain },
  joy: { label: 'Joy', color: '#c98500', icon: Sun },
  love: { label: 'Love', color: '#e0559f', icon: Heart },
  anger: { label: 'Anger', color: '#c8321f', icon: Angry },
  fear: { label: 'Fear', color: '#7a63d8', icon: ShieldAlert },
  surprise: { label: 'Surprise', color: '#0f9384', icon: Sparkles },
  neutral: { label: 'Neutral', color: '#66756d', icon: CircleMinus },
}

/** The emotions a model gave scores for, in the usual order. */
export const scoredEmotions = (scores: Scores): Emotion[] => EMOTIONS.filter((e) => scores[e] !== undefined)

/** Leaves neutral out where it has no messages, because the older models never choose it. */
export const listedEmotions = (hasNeutral: boolean): readonly Emotion[] => (hasNeutral ? EMOTIONS : SIX_EMOTIONS)

/** "sadness, joy and love" */
export const listNames = (emotions: readonly Emotion[]) =>
  `${emotions.slice(0, -1).join(', ')} and ${emotions.at(-1)}`

/** The limit to mention for a model that chooses from these emotions. Unknown is treated like the older models. */
export const choiceNote = (emotions: readonly Emotion[] | null | undefined) =>
  emotions?.includes('neutral') ? 'always picks one of seven emotions, including neutral' : 'always picks one of six emotions and has no neutral option'

export const TRUSTS = ['confident', 'uncertain', 'negated'] as const
export type Trust = (typeof TRUSTS)[number]

export function countTrust(items: { trust: Trust }[]): Record<Trust, number> {
  const counts = { confident: 0, uncertain: 0, negated: 0 }
  for (const { trust } of items) counts[trust]++
  return counts
}

/** Negation gets its own badge, unless the answer is also doubtful for another reason. */
export function trustOf(p: Prediction): Trust {
  if (p.uncertainty_reasons.some((reason) => reason !== 'possible_negation')) return 'uncertain'
  if (p.warnings.includes('possible_negation')) return 'negated'
  return p.status
}

export const TRUST_VIEW: Record<Trust, { lead: string; badge: string; style: string }> = {
  confident: { lead: 'Main emotion', badge: 'Confident', style: 'border-good/35 bg-good/10 text-good' },
  uncertain: { lead: 'Best guess', badge: 'Uncertain', style: 'border-caution/35 bg-caution/10 text-caution' },
  negated: { lead: 'Best guess', badge: 'May be reversed', style: 'border-caution/35 bg-caution/10 text-caution' },
}

/** Why an answer may be wrong, in plain words. */
export function doubts(p: Prediction): { title: string; detail: string }[] {
  const winner = EMOTION_VIEW[p.emotion].label.toLowerCase()
  const second = EMOTION_VIEW[p.runner_up].label.toLowerCase()
  const list = []
  if (p.warnings.includes('possible_negation')) {
    list.push({
      title: 'A key word may be negated',
      detail: `The model often misreads words like “not”, so it can take “not happy” for “happy”. The real emotion may be the opposite of ${winner}.`,
    })
  }
  if (p.uncertainty_reasons.includes('no_known_words')) {
    list.push({
      title: 'No familiar words',
      detail: 'The model knows none of these words, so this guess means very little.',
    })
  } else if (p.uncertainty_reasons.includes('low_margin')) {
    list.push({ title: 'Too close to call', detail: `The scores for ${winner} and ${second} are close. Treat this as a guess.` })
  }
  return list
}
