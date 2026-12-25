import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Day } from '../../lib/summary'

const short = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' })
const long = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })
const TICK = { fill: 'var(--color-muted)', fontSize: 12 }

export function ActivityTooltip({ day }: { day: Day }) {
  return (
    <div className="rounded-lg border border-line bg-raised px-3.5 py-2.5 text-sm shadow-lg shadow-black/30">
      <p className="font-semibold">{long.format(day.date)}</p>
      <p className="mt-1 text-soft">Confident: <span className="text-ink tabular-nums">{day.sure.toLocaleString('en')}</span></p>
      <p className="text-soft">Need a second look: <span className="text-ink tabular-nums">{day.unsure.toLocaleString('en')}</span></p>
    </div>
  )
}

export function ActivityChart({ days }: { days: Day[] }) {
  const data = days.map((d) => ({ ...d, name: short.format(d.date) }))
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
                const day = payload?.[0]?.payload as Day | undefined
                return active && day ? <ActivityTooltip day={day} /> : null
              }}
            />
            <Bar dataKey="sure" stackId="day" fill="var(--color-violet)" maxBarSize={22} radius={2} isAnimationActive={false} />
            <Bar dataKey="unsure" stackId="day" fill="var(--color-violet)" fillOpacity={0.4} maxBarSize={22} radius={2} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Messages analyzed each day</caption>
        <thead><tr><th scope="col">Day</th><th scope="col">Confident</th><th scope="col">Need a second look</th></tr></thead>
        <tbody>
          {data.map((d) => <tr key={d.name}><th scope="row">{d.name}</th><td>{d.sure}</td><td>{d.unsure}</td></tr>)}
        </tbody>
      </table>
    </div>
  )
}
