import { TriangleAlert } from 'lucide-react'
import type { Prediction } from '../../api/types'
import { EMOTION_VIEW } from '../../lib/emotions'

function reasons(p: Prediction): { title: string; detail: string }[] {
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

export function UncertaintyNotice({ prediction }: { prediction: Prediction }) {
  const list = reasons(prediction)
  if (list.length === 0) return null
  return (
    <ul className="space-y-4 rounded-2xl border border-caution/30 bg-notice p-5">
      {list.map(({ title, detail }) => (
        <li key={title} className="flex gap-3">
          <TriangleAlert className="mt-0.5 size-5 shrink-0 text-caution" aria-hidden />
          <div>
            <p className="font-semibold">{title}</p>
            <p className="mt-1 text-sm text-soft">{detail}</p>
          </div>
        </li>
      ))}
    </ul>
  )
}
