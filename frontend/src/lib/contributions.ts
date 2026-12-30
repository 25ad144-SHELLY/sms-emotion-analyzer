import type { Emotion, Explanation, Scores } from '../api/types'

export interface Contribution {
  term: string
  tfidf: number
  value: number
}

export interface Breakdown {
  start: number
  raises: Contribution[] // strongest first
  lowers: Contribution[] // strongest first
  raisedBy: number
  loweredBy: number
  omitted: number
  final: number
}

const sum = (list: Contribution[]) => list.reduce((total, c) => total + c.value, 0)

/** Only asked for emotions the model scored, so 0 is never used for a missing one. */
const of = (scores: Scores, emotion: Emotion) => scores[emotion] ?? 0

/** Splits the backend's exact contributions to one emotion's score. Nothing is estimated here. */
export function breakdown(e: Explanation, emotion: Emotion): Breakdown {
  const all = e.terms.map((t) => ({ term: t.term, tfidf: t.tfidf, value: of(t.contributions, emotion) }))
  const raises = all.filter((c) => c.value > 0).sort((a, b) => b.value - a.value)
  const lowers = all.filter((c) => c.value < 0).sort((a, b) => a.value - b.value)
  return {
    start: of(e.intercepts, emotion),
    raises,
    lowers,
    raisedBy: sum(raises),
    loweredBy: sum(lowers),
    omitted: of(e.omitted_contributions, emotion),
    final: of(e.scores, emotion),
  }
}

/** The terms with the largest effect in either direction, ordered from most raising to most lowering. */
export function strongest({ raises, lowers }: Breakdown, limit: number): Contribution[] {
  return [...raises, ...lowers]
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
    .slice(0, limit)
    .sort((a, b) => b.value - a.value)
}
