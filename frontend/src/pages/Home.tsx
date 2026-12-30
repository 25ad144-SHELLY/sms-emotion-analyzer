import { ArrowRight, ChartColumn, FileSpreadsheet, LoaderCircle, MessageSquareText } from 'lucide-react'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { explain } from '../api/client'
import { type Emotion, type Explanation, MAX_TEXT_CHARS } from '../api/types'
import { EmotionStage } from '../components/home/EmotionStage'
import { PageHeader } from '../components/layout/PageHeader'
import { EmotionResult } from '../components/results/EmotionResult'
import { ExplainLink } from '../components/results/ExplainLink'
import { UncertaintyNotice } from '../components/results/UncertaintyNotice'
import { ErrorNotice } from '../components/ui/ErrorNotice'
import { PRIVACY_NOTE_ID, PrivacyNote } from '../components/ui/PrivacyNote'
import { useMessageRequest } from '../hooks/useMessageRequest'
import { breakdown } from '../lib/contributions'
import { choiceNote, EMOTION_VIEW, TRUST_VIEW, trustOf } from '../lib/emotions'
import { HOME_EXAMPLES, TRICKY_EXAMPLE } from '../lib/homeExamples'
import { isBlank } from '../lib/text'

const NEXT = [
  { to: '/analyze', icon: MessageSquareText, title: 'Look closely at one message', text: 'See every score and how clear the answer is.' },
  { to: '/batch', icon: FileSpreadsheet, title: 'Analyze a whole file', text: 'Drop in a CSV with up to 5,000 messages.' },
  { to: '/dashboard', icon: ChartColumn, title: 'Spot patterns over time', text: 'Charts of everything saved in your history.' },
]

function Answer({ text, data }: { text: string; data: Explanation }) {
  const words = breakdown(data, data.emotion).raises.slice(0, 3)
  return (
    <div className="home-answer space-y-4">
      <EmotionResult prediction={data} text={text}>
        {words.length > 0 && (
          <div className="mt-5 flex flex-wrap items-center gap-2 text-sm">
            <span className="text-muted">Words that pointed here:</span>
            {words.map(({ term }) => <span key={term} className="rounded-md bg-raises/25 px-2 py-0.5 font-medium [overflow-wrap:anywhere]">{term}</span>)}
          </div>
        )}
        <ExplainLink text={text} className="mt-4 inline-flex min-h-6 items-center gap-1.5 text-sm font-medium text-soft underline-offset-4 hover:text-ink hover:underline">
          See how each word counted <ArrowRight className="size-4" aria-hidden />
        </ExplainLink>
      </EmotionResult>
      <UncertaintyNotice prediction={data} />
    </div>
  )
}

/** Where people start: one box, one tap, and a face that reacts. Nothing tried here is saved. */
export function Home({ emotions, onConnectionProblem }: { emotions: readonly Emotion[]; onConnectionProblem: () => void }) {
  const { view, busy, run } = useMessageRequest<Explanation>(explain, onConnectionProblem)
  const [text, setText] = useState('')
  const canSubmit = !busy && !isBlank(text)
  const data = view.state === 'result' ? view.data : null
  const face = useRef<HTMLDivElement>(null)
  const answer = useRef<HTMLDivElement>(null)

  // On narrow screens the face is below the form, so bring it into view when it reacts.
  useEffect(() => {
    if (view.state === 'empty' || window.matchMedia('(min-width: 64rem)').matches) return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const target = view.state === 'error' ? answer : face
    target.current?.scrollIntoView({ block: 'start', behavior: still ? 'auto' : 'smooth' })
  }, [view])

  function submit(event: FormEvent) {
    event.preventDefault()
    if (canSubmit) void run(text)
  }
  function tryExample(example: string) {
    setText(example)
    void run(example)
  }

  return (
    <>
      <div className="grid gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:grid-rows-[auto_1fr]">
        <div className="lg:pt-6">
          <PageHeader title="What does your message feel like?" large>
            Type a text message and watch the face react. EMOTIS finds its main emotion and shows you which words gave it away.
          </PageHeader>
          <form onSubmit={submit} className="mt-7 flex flex-col gap-2 rounded-2xl border border-line bg-panel p-2 transition-colors focus-within:border-accent sm:flex-row lg:flex-col">
            <input
              value={text} onChange={(e) => setText(e.target.value)} maxLength={MAX_TEXT_CHARS} autoComplete="off" enterKeyHint="go"
              aria-label="Your message" aria-describedby={PRIVACY_NOTE_ID} placeholder="Type a message…"
              className="min-w-0 bg-transparent px-3 py-3 text-lg outline-none sm:flex-1 lg:flex-none placeholder:text-muted"
            />
            <button
              type="submit" disabled={!canSubmit}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-accent px-5 py-3 font-semibold text-white transition hover:brightness-110 disabled:cursor-not-allowed disabled:bg-raised disabled:text-muted"
            >
              {busy ? 'Reading' : 'Find the emotion'}
              {busy ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : <ArrowRight className="size-4" aria-hidden />}
            </button>
          </form>
          <PrivacyNote className="mt-3" />
          <p className="mt-3 text-sm text-muted">
            Nothing you try here is saved. Feeling sneaky?{' '}
            <button type="button" onClick={() => tryExample(TRICKY_EXAMPLE)} className="min-h-6 font-medium text-soft underline underline-offset-4 hover:text-ink">
              Try to trick it
            </button>
          </p>
        </div>
        <div ref={face} className="scroll-mt-4 lg:row-span-2"><EmotionStage emotions={emotions} prediction={data} busy={busy} onPick={(e: Emotion) => tryExample(HOME_EXAMPLES[e])} /></div>
        <div ref={answer} aria-busy={busy} className={`scroll-mt-5 transition-opacity ${busy ? 'opacity-60' : ''}`}>
          <p role="status" className="sr-only">
            {!busy && data && `${TRUST_VIEW[trustOf(data)].lead}: ${EMOTION_VIEW[data.emotion].label}. ${TRUST_VIEW[trustOf(data)].badge}.`}
          </p>
          {view.state === 'error' && <ErrorNotice error={view.error} />}
          {view.state === 'result' && <Answer key={view.text} text={view.text} data={view.data} />}
        </div>
      </div>

      <section aria-labelledby="next" className="mt-14 border-t border-line pt-8">
        <h2 id="next" className="text-lg font-semibold">Ready for more?</h2>
        <ul className="mt-4 grid gap-3 md:grid-cols-3">
          {NEXT.map(({ to, icon: Icon, title, text: detail }) => (
            <li key={to}>
              <Link to={to} className="group flex h-full items-start gap-4 rounded-2xl border border-line bg-panel p-5 transition duration-200 hover:-translate-y-0.5 hover:border-accent/60 hover:bg-raised">
                <Icon className="mt-0.5 size-5 shrink-0 text-accent" aria-hidden />
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{title}</span>
                  <span className="mt-1 block text-sm text-muted">{detail}</span>
                </span>
                <ArrowRight className="mt-0.5 size-4 shrink-0 text-muted transition-transform group-hover:translate-x-1" aria-hidden />
              </Link>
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
