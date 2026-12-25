import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Unit } from '../../lib/period'
import type { Bucket } from '../../lib/summary'

const format = (options: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('en-GB', options)
const dayMonth = format({ day: 'numeric', month: 'short' })
const year = format({ year: 'numeric' })
const LABELS: Record<Unit, { short: Intl.DateTimeFormat; long: Intl.DateTimeFormat; title: string }> = {
  day: { short: dayMonth, long: format({ weekday: 'long', day: 'numeric', month: 'long' }), title: 'Day' },
  week: { short: dayMonth, long: format({ day: 'numeric', month: 'long' }), title: 'Week from' },
  month: { short: format({ month: 'short', year: '2-digit' }), long: format({ month: 'long', year: 'numeric' }), title: 'Month' },
  year: { short: year, long: year, title: 'Year' },
}
const TICK = { fill: 'var(--color-muted)', fontSize: 12 }

export function ActivityTooltip({ bucket, unit }: { bucket: Bucket; unit: Unit }) {
  return (
    <div className="rounded-lg border border-line bg-raised px-3.5 py-2.5 text-sm shadow-lg shadow-black/30">
      <p className="font-semibold">{unit === 'week' && 'Week from '}{LABELS[unit].long.format(bucket.date)}</p>
      <p className="mt-1 text-soft">Confident: <span className="text-ink tabular-nums">{bucket.sure.toLocaleString('en')}</span></p>
      <p className="text-soft">Need a second look: <span className="text-ink tabular-nums">{bucket.unsure.toLocaleString('en')}</span></p>
    </div>
  )
}

export function ActivityChart({ buckets, unit }: { buckets: Bucket[]; unit: Unit }) {
  const data = buckets.map((b) => ({ ...b, name: LABELS[unit].short.format(b.date) }))
  return (
    <div>
      <p aria-hidden className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-soft">
        <span className="flex items-center gap-2"><span className="size-2.5 rounded-sm bg-violet" aria-hidden />Confident</span>
        <span className="flex items-center gap-2"><span className="size-2.5 rounded-sm bg-violet/40" aria-hidden />Need a second look</span>
      </p>
      <div className="mt-4" aria-hidden>
        <ResponsiveContainer width="100%" height={208}>
          <BarChart data={data} margin={{ top: 4, right: 0, bottom: 0, left: 0 }} accessibilityLayer={false}>
            <CartesianGrid vertical={false} stroke="var(--color-line)" />
            <XAxis dataKey="name" axisLine={false} tickLine={false} tick={TICK} minTickGap={24} />
            <YAxis allowDecimals={false} width={40} axisLine={false} tickLine={false} tick={TICK} tickCount={4} />
            <Tooltip
              cursor={{ fill: 'var(--color-raised)', stroke: 'none' }} isAnimationActive={false}
              content={({ active, payload }) => {
                const bucket = payload?.[0]?.payload as Bucket | undefined
                return active && bucket ? <ActivityTooltip bucket={bucket} unit={unit} /> : null
              }}
            />
            <Bar dataKey="sure" stackId="day" fill="var(--color-violet)" maxBarSize={22} radius={2} isAnimationActive={false} />
            <Bar dataKey="unsure" stackId="day" fill="var(--color-violet)" fillOpacity={0.4} maxBarSize={22} radius={2} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Messages analyzed each {unit}</caption>
        <thead><tr><th scope="col">{LABELS[unit].title}</th><th scope="col">Confident</th><th scope="col">Need a second look</th></tr></thead>
        <tbody>
          {data.map((d) => <tr key={d.name}><th scope="row">{d.name}</th><td>{d.sure}</td><td>{d.unsure}</td></tr>)}
        </tbody>
      </table>
    </div>
  )
}
