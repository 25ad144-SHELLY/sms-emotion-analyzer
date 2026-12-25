import type { Prediction } from '../../api/types'
import { countTrust, TRUST_VIEW, TRUSTS, trustOf } from '../../lib/emotions'
import { countEmotions } from '../../lib/history'
import { formatShare } from '../../lib/text'
import { EmotionBars } from '../charts/EmotionBars'
import { Card } from '../ui/Card'

export function BatchSummary({ predictions, skipped }: { predictions: Prediction[]; skipped: number }) {
  const items = predictions.map((p) => ({ emotion: p.emotion, trust: trustOf(p) }))
  const status = countTrust(items)
  const facts: { label: string; value: number; share?: string }[] = [
    { label: 'Analyzed', value: items.length },
    ...TRUSTS.map((t) => ({ label: TRUST_VIEW[t].badge, value: status[t], share: formatShare(status[t], items.length) })),
    { label: 'Skipped', value: skipped },
  ]
  return (
    <Card title="Emotions in this file" hint="Percentages are shares of the analyzed messages. Faded bars are uncertain or may be reversed, so treat them as guesses.">
      <div className="space-y-6">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 border-b border-line pb-6 sm:grid-cols-5">
          {facts.map(({ label, value, share }) => (
            <div key={label} className="flex flex-col">
              <dt className="order-2 text-sm text-muted">{label}</dt>
              <dd className="text-2xl font-semibold tracking-tight tabular-nums">{value.toLocaleString('en')}</dd>
              {share && <dd className="order-3 text-sm text-muted tabular-nums">{share}</dd>}
            </div>
          ))}
        </dl>
        <EmotionBars counts={countEmotions(items)} />
      </div>
    </Card>
  )
}
