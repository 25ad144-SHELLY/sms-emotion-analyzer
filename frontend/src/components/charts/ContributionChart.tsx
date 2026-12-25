import { Bar, BarChart, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Contribution } from '../../lib/contributions'
import { formatContribution, formatScore } from '../../lib/text'

const shorten = (term: string) => (term.length > 15 ? `${term.slice(0, 14)}…` : term)

export function ContributionTooltip({ item, emotion }: { item: Contribution; emotion: string }) {
  return (
    <div className="max-w-64 rounded-lg border border-line bg-raised px-3.5 py-2.5 text-sm shadow-lg shadow-black/30">
      <p className="font-semibold break-words">{item.term}</p>
      <p className="mt-1 text-soft">
        {item.value > 0 ? 'Raises' : 'Lowers'} the {emotion} score: <span className="text-ink tabular-nums">{formatContribution(item.value)}</span>
      </p>
      <p className="text-soft">TF-IDF weight: <span className="text-ink tabular-nums">{item.tfidf.toFixed(4)}</span></p>
    </div>
  )
}

interface LabelProps { x?: number | string; y?: number | string; width?: number | string; height?: number | string; value?: unknown }

function ValueLabel({ x, y, width, height, value }: LabelProps) {
  const amount = Number(value)
  // Bars below zero can arrive with a negative width, so work from the two edges.
  const edges = [Number(x), Number(x) + Number(width)]
  const left = amount < 0
  return (
    <text
      x={left ? Math.min(...edges) - 6 : Math.max(...edges) + 6} y={Number(y) + Number(height) / 2}
      dominantBaseline="central" textAnchor={left ? 'end' : 'start'} fontSize={12} fill="var(--color-soft)"
    >
      {amount > 0 ? '+' : ''}{formatScore(amount)}
    </text>
  )
}

/**
 * One bar per term, to the right of zero if it raises the score and to the left if it lowers it.
 * Hidden from screen readers, so always show it with a ContributionTable.
 */
export function ContributionChart({ items, emotion }: { items: Contribution[]; emotion: string }) {
  const reach = Math.max(...items.map((i) => Math.abs(i.value)))
  const low = items.some((i) => i.value < 0) ? Math.min(...items.map((i) => i.value)) - reach * 0.2 : 0
  const high = items.some((i) => i.value > 0) ? Math.max(...items.map((i) => i.value)) + reach * 0.2 : 0
  return (
    <div aria-hidden>
      <ResponsiveContainer width="100%" height={items.length * 36 + 8}>
        <BarChart data={items} layout="vertical" accessibilityLayer={false} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
          <XAxis type="number" domain={[low, high]} hide />
          <YAxis
            type="category" dataKey="term" width={112} interval={0} axisLine={false} tickLine={false}
            tick={{ fill: 'var(--color-soft)', fontSize: 13 }} tickFormatter={shorten}
          />
          <Tooltip
            cursor={{ fill: 'var(--color-raised)', stroke: 'none' }} isAnimationActive={false}
            content={({ active, payload }) => {
              const item = payload?.[0]?.payload as Contribution | undefined
              return active && item ? <ContributionTooltip item={item} emotion={emotion} /> : null
            }}
          />
          <ReferenceLine x={0} stroke="var(--color-muted)" strokeOpacity={0.6} />
          <Bar dataKey="value" barSize={14} radius={[0, 4, 4, 0]} isAnimationActive={false}>
            {items.map((i) => <Cell key={i.term} fill={i.value > 0 ? 'var(--color-raises)' : 'var(--color-lowers)'} />)}
            <LabelList dataKey="value" content={(props) => <ValueLabel {...(props as LabelProps)} />} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
