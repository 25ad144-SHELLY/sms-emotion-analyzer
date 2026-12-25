import { lazy, Suspense, useEffect, useState } from 'react'
import { useLocation } from 'react-router'
import { explain } from '../api/client'
import type { Explanation } from '../api/types'
import { PageHeader } from '../components/layout/PageHeader'
import { MessageForm } from '../components/MessageForm'
import { ContributionTable } from '../components/results/ContributionTable'
import { EmotionPicker } from '../components/results/EmotionPicker'
import { EmotionResult } from '../components/results/EmotionResult'
import { HowToRead } from '../components/results/HowToRead'
import { ResultArea } from '../components/results/ResultArea'
import { ScoreSum } from '../components/results/ScoreSum'
import { UncertaintyNotice } from '../components/results/UncertaintyNotice'
import { UnusedWords } from '../components/results/UnusedWords'
import { Card } from '../components/ui/Card'
import { useMessageRequest } from '../hooks/useMessageRequest'
import { breakdown, strongest } from '../lib/contributions'
import { EMOTION_VIEW } from '../lib/emotions'

const CHART_LIMIT = 10
// The chart library is large, so it is only downloaded when there is something to draw.
const ContributionChart = lazy(() =>
  import('../components/charts/ContributionChart').then((m) => ({ default: m.ContributionChart })))

function ExplanationResult({ text, data }: { text: string; data: Explanation }) {
  const [emotion, setEmotion] = useState(data.emotion)
  const parts = breakdown(data, emotion)
  const bars = strongest(parts, CHART_LIMIT)
  const total = parts.raises.length + parts.lowers.length
  const name = EMOTION_VIEW[emotion].label.toLowerCase()
  return (
    <>
      <EmotionResult prediction={data} text={text} />
      <UncertaintyNotice prediction={data} />
      <Card title="How the score adds up" hint="Choose an emotion to see how the model reached its score.">
        <EmotionPicker value={emotion} predicted={data.emotion} onChange={setEmotion} />
        <div className="mt-5"><ScoreSum parts={parts} omittedTerms={data.omitted_terms} /></div>
      </Card>
      <Card
        title={`Words behind the ${name} score`}
        hint={
          total > CHART_LIMIT ? `The ${CHART_LIMIT} strongest of ${total}. The table lists them all.`
            : total > 0 ? 'Point at or tap a bar for its exact value.' : undefined
        }
      >
        {bars.length > 0 ? (
          <>
            <Suspense fallback={<div style={{ height: bars.length * 36 + 8 }} />}>
              <ContributionChart items={bars} emotion={name} />
            </Suspense>
            <div className="mt-6"><ContributionTable key={emotion} parts={parts} emotion={name} /></div>
          </>
        ) : (
          <p className="text-sm text-soft">
            The model knows none of these words, so there are no contributions to show. The final score is just the starting score.
          </p>
        )}
      </Card>
      <Card title="How to read this"><HowToRead /></Card>
      <Card title="What the model read"><UnusedWords tokens={data.unknown_tokens} modelInput={data.model_input} /></Card>
    </>
  )
}

function passedText(state: unknown): string {
  const text = (state as { text?: unknown } | null)?.text
  return typeof text === 'string' ? text : ''
}

export function Explain({ onConnectionProblem }: { onConnectionProblem: () => void }) {
  const { view, busy, run } = useMessageRequest(explain, onConnectionProblem)
  const text = passedText(useLocation().state)
  useEffect(() => {
    if (text) void run(text)
  }, [text, run])

  return (
    <>
      <PageHeader title="Explain a prediction">See exactly how much each word moved the model’s score.</PageHeader>

      <div className="mt-8 grid items-start gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <MessageForm initialText={text} action="Explain" busyAction="Explaining" busy={busy} onSubmit={run} />
        <ResultArea
          view={view} busy={busy}
          empty={
            <>
              <p className="font-medium">Your explanation will appear here</p>
              <p className="mx-auto mt-2 max-w-sm text-sm text-muted">
                Each word adds to or subtracts from an emotion’s score. The highest total wins.
              </p>
            </>
          }
        >
          {(message, data) => <ExplanationResult key={JSON.stringify([message, data.emotion])} text={message} data={data} />}
        </ResultArea>
      </div>
    </>
  )
}
