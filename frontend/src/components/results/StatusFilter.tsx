import { type Trust, TRUST_VIEW, TRUSTS } from '../../lib/emotions'

interface Props {
  /** Nothing chosen means everything is shown. */
  chosen: ReadonlySet<Trust>
  counts: Record<Trust, number>
  onChange: (chosen: ReadonlySet<Trust>) => void
}

/** Statuses can be combined, for example Uncertain with May be reversed. */
export function StatusFilter({ chosen, counts, onChange }: Props) {
  const toggle = (trust: Trust) => {
    const next = new Set(chosen)
    if (!next.delete(trust)) next.add(trust)
    onChange(next.size === TRUSTS.length ? new Set() : next)
  }
  const style = (on: boolean) =>
    `rounded-lg border px-3 py-2 font-medium transition-colors ${on ? 'border-accent/70 bg-raised text-ink' : 'border-line text-soft hover:border-accent/60 hover:text-ink'}`
  return (
    <div role="group" aria-label="Status" className="flex flex-wrap gap-2">
      <button type="button" aria-pressed={chosen.size === 0} onClick={() => onChange(new Set())} className={style(chosen.size === 0)}>All</button>
      {TRUSTS.map((trust) => (
        <button key={trust} type="button" aria-pressed={chosen.has(trust)} onClick={() => toggle(trust)} className={style(chosen.has(trust))}>
          {TRUST_VIEW[trust].badge} <span className="font-normal text-muted tabular-nums">{counts[trust].toLocaleString('en')}</span>
        </button>
      ))}
    </div>
  )
}
