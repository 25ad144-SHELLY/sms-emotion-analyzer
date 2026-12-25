import type { Ref } from 'react'
import { type Period, toField } from '../../lib/period'

const PERIODS: { value: Period; label: string }[] = [
  { value: 'all', label: 'All time' }, { value: '7', label: 'Last 7 days' }, { value: '30', label: 'Last 30 days' },
  { value: '90', label: 'Last 90 days' }, { value: 'custom', label: 'Custom dates' },
]
const FIELD = 'rounded-lg border border-line bg-raised px-3 py-2 text-sm text-ink'

export interface Dates { from: string; to: string }

interface Props {
  ref?: Ref<HTMLSelectElement>
  period: Period
  dates: Dates
  onPeriod: (period: Period) => void
  onDates: (dates: Dates) => void
}

export function PeriodPicker({ ref, period, dates, onPeriod, onDates }: Props) {
  const today = toField(new Date())
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-3 text-sm text-soft">
      <select ref={ref} aria-label="Period" value={period} onChange={(e) => onPeriod(e.target.value as Period)} className={FIELD}>
        {PERIODS.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
      </select>
      {period === 'custom' && (
        <>
          <label className="flex items-center gap-2">
            From <input type="date" min="2000-01-01" max={today} value={dates.from} onChange={(e) => onDates({ ...dates, from: e.target.value })} className={FIELD} />
          </label>
          <label className="flex items-center gap-2">
            To <input type="date" min="2000-01-01" max={today} value={dates.to} onChange={(e) => onDates({ ...dates, to: e.target.value })} className={FIELD} />
          </label>
        </>
      )}
    </div>
  )
}
