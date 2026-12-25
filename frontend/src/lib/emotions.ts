import { Angry, CloudRain, Heart, type LucideIcon, ShieldAlert, Sparkles, Sun } from 'lucide-react'
import type { Emotion, Prediction } from '../api/types'

// Neighbouring colours were checked for colour-blind separation on the panel background, but six colours
// can never all be told apart, so always show the emotion's name beside its colour.
export const EMOTION_VIEW: Record<Emotion, { label: string; color: string; icon: LucideIcon }> = {
  sadness: { label: 'Sadness', color: '#2a78d6', icon: CloudRain },
  joy: { label: 'Joy', color: '#c98500', icon: Sun },
  love: { label: 'Love', color: '#e0559f', icon: Heart },
  anger: { label: 'Anger', color: '#c8321f', icon: Angry },
  fear: { label: 'Fear', color: '#7a63d8', icon: ShieldAlert },
  surprise: { label: 'Surprise', color: '#0f9384', icon: Sparkles },
}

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
