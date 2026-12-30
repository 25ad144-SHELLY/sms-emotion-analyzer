import { ArrowRight, FileSpreadsheet, FlaskConical, MessageSquareText } from 'lucide-react'
import { lazy, Suspense, useRef, useState } from 'react'
import { Link } from 'react-router'
import { EmotionBars } from '../components/charts/EmotionBars'
import { HistoryStatus } from '../components/history/HistoryStatus'
import { type Dates, PeriodPicker } from '../components/dashboard/PeriodPicker'
import { PageHeader } from '../components/layout/PageHeader'
import { EmotionTag } from '../components/results/ResultTable'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import type { HistoryState } from '../hooks/useHistory'
import { readOldHistory } from '../lib/oldHistory'
import { allTime, customRange, lastDays, type Period, toField, within } from '../lib/period'
import { sampleHistory } from '../lib/sampleHistory'
import { activity, emotionMix, type Scope, totals } from '../lib/summary'
import { formatLocalTimestamp, formatShare, formatTime } from '../lib/text'

const n = (value: number) => value.toLocaleString('en')
const SCOPES: { value: Scope; label: string }[] = [
  { value: 'all', label: 'Everything' }, { value: 'messages', label: 'Single messages' }, { value: 'files', label: 'Batch files' },
]
const ActivityChart = lazy(() => import('../components/charts/ActivityChart').then((m) => ({ default: m.ActivityChart })))
const LINK = 'inline-flex min-h-6 items-center gap-1.5 text-sm font-medium text-soft underline-offset-4 hover:text-ink hover:underline'

export function Dashboard({ history: state }: { history: HistoryState }) {
  const { saved } = state
  const [hasOld] = useState(() => readOldHistory() !== null)
  const [scope, setScope] = useState<Scope>('all')
  const [period, setPeriod] = useState<Period>('all')
  const [dates, setDates] = useState<Dates>(() => ({ from: toField(lastDays(30).from), to: toField(new Date()) }))
  const periodBox = useRef<HTMLSelectElement>(null)
  if (!saved) { // no sample data here: it would look as if the history were empty
    return (
      <>
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-5"><PageHeader title="Dashboard">Based on what is saved in your history.</PageHeader></div>
        <div className="mt-6"><HistoryStatus history={state} /></div>
      </>
    )
  }
  const isSample = saved.messages.length + saved.files.length === 0
  const everything = isSample ? sampleHistory() : saved
  const range = period === 'all' ? allTime(everything) : period === 'custom' ? customRange(dates.from, dates.to) : lastDays(Number(period))
  const history = range ? within(everything, range) : { ...everything, messages: [], files: [] }
  const files = scope === 'messages' ? [] : history.files
  const messages = scope === 'files' ? [] : history.messages
  const counts = emotionMix(history, scope)
  const { count, sure } = totals(counts)
  const chart = range && activity(history, scope, range)
  const inFiles = totals(emotionMix(history, 'files')).count
  const nothingSaved = scope === 'files' ? everything.files.length === 0 : scope === 'messages' && everything.messages.length === 0
  const facts: { label: string; value: number; share?: string }[] = [
    { label: 'Messages analyzed', value: count },
    { label: 'Confident', value: sure, share: formatShare(sure, count) },
    { label: 'Need a second look', value: count - sure, share: formatShare(count - sure, count) },
  ]

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-5">
        <PageHeader title="Dashboard">
          {isSample ? 'A preview of what your results will look like.' : 'Based on what is saved in your history.'}
        </PageHeader>
        <div role="group" aria-label="Show" className="flex flex-wrap rounded-lg border border-line p-1 text-sm font-medium">
          {SCOPES.map(({ value, label }) => (
            <button
              key={value} type="button" aria-pressed={scope === value} onClick={() => setScope(value)}
              className={`rounded-md px-3 py-1.5 transition-colors ${scope === value ? 'bg-raised text-ink' : 'text-muted hover:text-ink'}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-6"><PeriodPicker ref={periodBox} period={period} dates={dates} onPeriod={setPeriod} onDates={setDates} /></div>

      <div className="mt-6 space-y-6">
        <HistoryStatus history={state} />
        {isSample && (
          <section aria-label="Sample data" className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-2xl border border-warm bg-warm/15 p-5">
            <FlaskConical className="size-5 shrink-0 text-accent" aria-hidden />
            <div className="min-w-0 flex-1 basis-60">
              <p className="font-semibold">Sample data</p>
              <p className="mt-0.5 text-sm text-soft">
                These numbers are made up. {saved.saving ? 'Your own replace them after your first analysis.' : 'Turn on saving in History to see your own.'}
              </p>
              {hasOld && (
                <p className="mt-2 text-sm text-soft">
                  This browser still has results from before there were accounts. <Link to="/history" className="font-medium underline underline-offset-4 hover:text-ink">Add them in History</Link>
                </p>
              )}
            </div>
            <Link to={saved.saving ? '/analyze' : '/history'} className={LINK}>
              {saved.saving ? 'Analyze a message' : 'Open History'} <ArrowRight className="size-4" aria-hidden />
            </Link>
          </section>
        )}

        {!range ? (
          <Notice>
            Choose a start date and an end date. The start can’t be after the end.
          </Notice>
        ) : count === 0 ? (
          <div className="rounded-2xl border border-dashed border-line p-8 text-center text-sm text-muted">
            <p>
              {nothingSaved ? (scope === 'files' ? 'No files in your history yet.' : 'No single messages in your history yet.')
                : period === 'all' ? 'No messages were analyzed.' : 'Nothing was analyzed in this period.'}
            </p>
            {!nothingSaved && period !== 'all' && (
              <Button className="mt-4" onClick={() => { setPeriod('all'); periodBox.current?.focus() }}>Show all time</Button>
            )}
          </div>
        ) : (
          <>
            <section aria-label="Totals" className="rounded-2xl border border-line bg-linear-to-br from-warm/25 via-panel via-55% to-panel p-5 sm:p-7">
              <dl className="grid grid-cols-2 gap-x-10 gap-y-5 sm:grid-cols-[2fr_1fr_1fr] sm:items-end">
                {facts.map(({ label, value, share }, i) => (
                  <div key={label} className={`flex flex-col ${i === 0 ? 'col-span-2 sm:col-span-1' : ''}`}>
                    <dt className="order-2 mt-1 text-sm text-soft">{label}</dt>
                    <dd className={`font-semibold tracking-tight tabular-nums ${i === 0 ? 'text-5xl' : 'text-2xl'}`}>{n(value)}</dd>
                    {share && <dd className="order-3 text-sm text-muted tabular-nums">{share}</dd>}
                  </div>
                ))}
              </dl>
              <ul aria-label="Where they came from" className="mt-6 flex flex-wrap gap-x-8 gap-y-2 border-t border-line pt-4 text-sm text-soft">
                {scope !== 'files' && (
                  <li className="flex items-center gap-2"><MessageSquareText className="size-4 shrink-0 text-accent" aria-hidden />{n(messages.length)} typed in the Analyzer</li>
                )}
                {scope !== 'messages' && (
                  <li className="flex items-center gap-2"><FileSpreadsheet className="size-4 shrink-0 text-accent" aria-hidden />{n(inFiles)} from {n(files.length)} batch {files.length === 1 ? 'file' : 'files'}</li>
                )}
              </ul>
            </section>
            <div className="grid items-start gap-6 xl:grid-cols-2">
              <Card title="Emotions" hint="Percentages are shares of these messages, not probabilities. Faded bars are uncertain or may be reversed.">
                <EmotionBars counts={counts} />
              </Card>
              {chart && (
                <Card title="Activity" hint={`Messages analyzed each ${chart.unit}.`}>
                  <Suspense fallback={<div className="h-61" />}><ActivityChart {...chart} /></Suspense>
                </Card>
              )}
            </div>
            {messages.length > 0 && (
              <Card title="Latest single messages" hint="Typed in the Analyzer.">
                <ul className="-mt-3 text-sm">
                  {messages.slice(0, 5).map((m) => (
                    <li key={m.id} className="flex items-start justify-between gap-4 border-t border-line py-3 first:border-0">
                      <div className="min-w-0">
                        <p className="line-clamp-2 [overflow-wrap:anywhere]">{m.text}</p>
                        <p className="mt-0.5 text-xs text-muted">{formatTime(m.at)}</p>
                        {(m.receivedAt !== null || m.analyzedAt !== null) && (
                          <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-muted tabular-nums">
                            {formatLocalTimestamp(m.receivedAt) && <span>Received: {formatLocalTimestamp(m.receivedAt)}</span>}
                            {formatLocalTimestamp(m.analyzedAt) && <span>Analyzed: {formatLocalTimestamp(m.analyzedAt)}</span>}
                          </p>
                        )}
                      </div>
                      <div className="w-28 shrink-0"><EmotionTag emotion={m.emotion} trust={m.trust} /></div>
                    </li>
                  ))}
                </ul>
                {!isSample && <Link to="/history" className={`mt-3 ${LINK}`}>See all history <ArrowRight className="size-4" aria-hidden /></Link>}
              </Card>
            )}
            {files.length > 0 && (
              <Card title="Latest batch files" hint="Totals only. Messages from files are never kept.">
                <ul className="-mt-3 text-sm">
                  {files.slice(0, 5).map((f) => {
                    const file = totals(f.emotions)
                    return (
                      <li key={f.id} className="flex items-start justify-between gap-4 border-t border-line py-3 first:border-0">
                        <div className="min-w-0">
                          <p className="truncate font-medium">{f.name}</p>
                          <p className="mt-0.5 text-xs text-muted">{formatTime(f.at)}</p>
                        </div>
                        <p className="shrink-0 text-right tabular-nums">{n(file.count)} analyzed<span className="block text-xs text-muted">{n(file.count - file.sure)} unsure</span></p>
                      </li>
                    )
                  })}
                </ul>
              </Card>
            )}
          </>
        )}
      </div>
    </>
  )
}
