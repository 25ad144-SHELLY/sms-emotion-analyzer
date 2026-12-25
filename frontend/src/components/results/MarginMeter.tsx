import { formatScore } from '../../lib/text'

/** Shows how far the winner is ahead of the runner-up, against the uncertainty threshold. */
export function MarginMeter({ margin, threshold }: { margin: number; threshold: number }) {
  const max = Math.max(2, threshold * 1.5, margin * 1.15) // never full, which would suggest 100%
  const clear = margin >= threshold
  const at = (value: number) => `${(value / max) * 100}%`
  return (
    <div>
      <p className="flex items-baseline gap-2.5">
        <span className="text-3xl font-semibold tracking-tight tabular-nums">{formatScore(margin)}</span>
        <span className="text-sm text-soft">{clear ? 'above' : 'below'} the {formatScore(threshold)} threshold</span>
      </p>
      <div className="relative mt-4 h-2 rounded-full bg-raised" aria-hidden>
        <div className={`h-full rounded-full ${clear ? 'bg-linear-to-r from-violet to-blue' : 'bg-caution'}`} style={{ width: at(margin) }} />
        <div className="absolute -inset-y-1.5 w-0.5 -translate-x-1/2 rounded-full bg-ink ring-2 ring-panel" style={{ left: at(threshold) }} />
      </div>
      <div className="relative mt-3 h-4 text-xs text-muted" aria-hidden>
        <span className="absolute -translate-x-1/2" style={{ left: at(threshold) }}>Threshold</span>
      </div>
    </div>
  )
}
