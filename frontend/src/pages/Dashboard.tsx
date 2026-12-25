import { ArrowRight, FlaskConical } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router'
import { EmotionBars } from '../components/charts/EmotionBars'
import { PageHeader } from '../components/layout/PageHeader'
import { EmotionTag } from '../components/results/ResultTable'
import { Card } from '../components/ui/Card'
import { useHistory } from '../lib/history'
import { sampleHistory } from '../lib/sampleHistory'
import { activity, emotionMix, type Scope, totals } from '../lib/summary'
import { formatTime } from '../lib/text'

const DAYS = 14
const SCOPES: { value: Scope; label: string }[] = [
  { value: 'all', label: 'Everything' }, { value: 'messages', label: 'Single messages' }, { value: 'files', label: 'Files' },
]
const ActivityChart = lazy(() => import('../components/charts/ActivityChart').then((m) => ({ default: m.ActivityChart })))
const LINK = 'inline-flex min-h-6 items-center gap-1.5 text-sm font-medium text-soft underline-offset-4 hover:text-ink hover:underline'

export function Dashboard() {
  const saved = useHistory()
  const [scope, setScope] = useState<Scope>('all')
  const isSample = saved.messages.length + saved.files.length === 0
  const history = isSample ? sampleHistory() : saved
  const counts = emotionMix(history, scope)
  const { count, sure } = totals(counts)
  const days = activity(history, scope, DAYS)
  const facts = [
    { label: 'Messages analyzed', value: count },
    { label: 'Confident', value: sure },
    { label: 'Need a second look', value: count - sure },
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

      <div className="mt-8 space-y-6">
        {isSample && (
          <section aria-label="Sample data" className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-2xl border border-violet/40 bg-violet/10 p-5">
            <FlaskConical className="size-5 shrink-0 text-violet" aria-hidden />
            <div className="min-w-0 flex-1 basis-60">
              <p className="font-semibold">Sample data</p>
              <p className="mt-0.5 text-sm text-soft">
                These numbers are made up. {saved.saving ? 'Your own replace them after your first analysis.' : 'Turn on saving in History to see your own.'}
              </p>
            </div>
            <Link to={saved.saving ? '/analyze' : '/history'} className={LINK}>
              {saved.saving ? 'Analyze a message' : 'Open History'} <ArrowRight className="size-4" aria-hidden />
            </Link>
          </section>
        )}

        {count === 0 ? (
          <p className="rounded-2xl border border-dashed border-line p-8 text-center text-sm text-muted">
            {scope === 'files' ? 'No files in your history yet.' : 'No single messages in your history yet.'}
          </p>
        ) : (
          <>
            <dl className="grid grid-cols-2 gap-x-10 gap-y-5 rounded-2xl border border-line bg-linear-to-br from-violet/16 via-panel via-55% to-panel p-5 sm:grid-cols-[2fr_1fr_1fr] sm:items-end sm:p-7">
              {facts.map(({ label, value }, i) => (
                <div key={label} className={`flex flex-col-reverse ${i === 0 ? 'col-span-2 sm:col-span-1' : ''}`}>
                  <dt className="mt-1 text-sm text-soft">{label}</dt>
                  <dd className={`font-semibold tracking-tight tabular-nums ${i === 0 ? 'text-5xl' : 'text-2xl'}`}>{value.toLocaleString('en')}</dd>
                </div>
              ))}
            </dl>
            <div className="grid items-start gap-6 xl:grid-cols-2">
              <Card title="Emotions" hint="Faded bars are uncertain or possibly reversed, so treat them as guesses.">
                <EmotionBars counts={counts} />
              </Card>
              <Card title={`Last ${DAYS} days`} hint="Messages analyzed each day.">
                {days.some((d) => d.sure + d.unsure > 0) ? (
                  <Suspense fallback={<div className="h-61" />}><ActivityChart days={days} /></Suspense>
                ) : <p className="text-sm text-muted">Nothing was analyzed in the last {DAYS} days.</p>}
              </Card>
            </div>
            {scope !== 'files' && history.messages.length > 0 && (
              <Card title="Latest messages">
                <ul className="-mt-3 text-sm">
                  {history.messages.slice(0, 5).map((m) => (
                    <li key={m.id} className="flex items-start justify-between gap-4 border-t border-line py-3 first:border-0">
                      <div className="min-w-0">
                        <p className="line-clamp-2 [overflow-wrap:anywhere]">{m.text}</p>
                        <p className="mt-0.5 text-xs text-muted">{formatTime(m.at)}</p>
                      </div>
                      <div className="w-28 shrink-0"><EmotionTag emotion={m.emotion} trust={m.trust} /></div>
                    </li>
                  ))}
                </ul>
                {!isSample && <Link to="/history" className={`mt-3 ${LINK}`}>See all history <ArrowRight className="size-4" aria-hidden /></Link>}
              </Card>
            )}
          </>
        )}
      </div>
    </>
  )
}
