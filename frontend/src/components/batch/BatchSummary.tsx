import type { Prediction } from '../../api/types'
import { trustOf } from '../../lib/emotions'
import { countEmotions } from '../../lib/history'
import { totals } from '../../lib/summary'
import { EmotionBars } from '../charts/EmotionBars'
import { Card } from '../ui/Card'

export function BatchSummary({ predictions, skipped }: { predictions: Prediction[]; skipped: number }) {
  const counts = countEmotions(predictions.map((p) => ({ emotion: p.emotion, trust: trustOf(p) })))
  const { count, sure } = totals(counts)
  const facts = [
    { label: 'Analyzed', value: count },
    { label: 'Confident', value: sure },
    { label: 'Need a second look', value: count - sure },
    { label: 'Skipped', value: skipped },
  ]
  return (
    <Card title="Emotions in this file" hint="Faded bars are uncertain or possibly reversed, so treat them as guesses.">
      <div className="grid gap-8 md:grid-cols-[13rem_minmax(0,1fr)]">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-1">
          {facts.map(({ label, value }) => (
            <div key={label} className="flex flex-col-reverse">
              <dt className="text-sm text-muted">{label}</dt>
              <dd className="text-2xl font-semibold tracking-tight tabular-nums">{value.toLocaleString('en')}</dd>
            </div>
          ))}
        </dl>
        <EmotionBars counts={counts} />
      </div>
    </Card>
  )
}
