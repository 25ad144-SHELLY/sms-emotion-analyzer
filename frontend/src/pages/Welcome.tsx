import { ArrowRight, ChartColumn, FileSpreadsheet, Network } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import type { Emotion } from '../api/types'
import { Face } from '../components/home/Face'
import { PageHeader } from '../components/layout/PageHeader'
import { choiceNote, EMOTION_VIEW } from '../lib/emotions'

const FEATURES = [
  { icon: Network, title: 'See why', text: 'Every answer shows which words led to it, and says when it is only a guess.' },
  { icon: FileSpreadsheet, title: 'Analyze whole files', text: 'Drop in a CSV with up to 5,000 messages and download the results.' },
  { icon: ChartColumn, title: 'Your own dashboard', text: 'Your history and charts belong to your account. Other users can’t see them.' },
]

/** The first page for visitors. The face is only a toy here: analyzing messages needs an account. */
export function Welcome({ noBackend, emotions }: { noBackend: boolean; emotions: readonly Emotion[] }) {
  const [mood, setMood] = useState<Emotion | null>(null)
  const color = mood ? EMOTION_VIEW[mood].color : 'var(--color-warm)'
  return (
    <>
      <div className="grid items-center gap-x-12 gap-y-10 lg:grid-cols-2">
        <div>
          <PageHeader title="Find the feeling in every message" large>
            EMOTIS reads a short English text message, names its main emotion and shows you which words gave it away.
          </PageHeader>
          {noBackend ? (
            <p role="status" className="mt-8 max-w-xl rounded-2xl border border-caution/30 bg-notice p-5 text-sm text-soft">
              This online copy has no backend, so accounts and analysis don’t work here. To try everything,{' '}
              <a href="https://github.com/25ad144-SHELLY/sms-emotion-analyzer#run-it" className="font-medium underline underline-offset-4 hover:text-ink">run EMOTIS on your own computer</a>.
            </p>
          ) : (
            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link to="/signup" className="inline-flex items-center gap-2 rounded-xl bg-accent px-5 py-3 font-semibold text-white transition hover:brightness-110">
                Create your account <ArrowRight className="size-4" aria-hidden />
              </Link>
              <Link to="/login" className="inline-flex items-center rounded-xl border border-line px-5 py-3 font-semibold text-soft transition hover:border-accent/60 hover:text-ink">I have an account</Link>
            </div>
          )}
        </div>
        <div>
          <div className="relative mx-auto w-full max-w-72 sm:max-w-80">
            <div className="stage-glow absolute inset-0 rounded-full opacity-35 blur-3xl" style={{ backgroundColor: color }} aria-hidden />
            <div className="relative p-[12%]"><Face mood={mood ?? 'idle'} /></div>
          </div>
          <div role="group" aria-label="Change the face" className="mx-auto mt-4 flex max-w-md flex-wrap justify-center gap-2">
            {emotions.map((emotion) => {
              const { label, color: own, icon: Icon } = EMOTION_VIEW[emotion]
              return (
                <button
                  key={emotion} type="button" aria-pressed={mood === emotion} onClick={() => setMood(mood === emotion ? null : emotion)}
                  className={`inline-flex min-h-10 items-center gap-2 rounded-full border px-3.5 text-sm font-medium transition-colors ${mood === emotion ? 'border-ink/60 bg-panel text-ink' : 'border-line text-soft hover:border-accent/60 hover:text-ink'}`}
                >
                  <Icon className="size-4" style={{ color: own }} aria-hidden /> {label}
                </button>
              )
            })}
          </div>
        </div>
      </div>
      <section aria-labelledby="features" className="mt-14 border-t border-line pt-8">
        <h2 id="features" className="text-lg font-semibold">What you can do</h2>
        <ul className="mt-4 grid gap-3 md:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <li key={title} className="flex items-start gap-4 rounded-2xl border border-line bg-panel p-5">
              <Icon className="mt-0.5 size-5 shrink-0 text-accent" aria-hidden />
              <div>
                <h3 className="font-medium">{title}</h3>
                <p className="mt-1 text-sm text-muted">{text}</p>
              </div>
            </li>
          ))}
        </ul>
        <p className="mt-6 max-w-3xl text-sm text-muted">
          Treat every answer as a guess. The model learned from Twitter messages, {choiceNote(emotions)}. It ignores emoji and often misreads words like “not”.
        </p>
      </section>
    </>
  )
}
