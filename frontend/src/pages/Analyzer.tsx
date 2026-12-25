import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router'
import { predict } from '../api/client'
import { ScoreBars } from '../components/charts/ScoreBars'
import { PageHeader } from '../components/layout/PageHeader'
import { MessageForm } from '../components/MessageForm'
import { EmotionResult } from '../components/results/EmotionResult'
import { MarginMeter } from '../components/results/MarginMeter'
import { ResultArea } from '../components/results/ResultArea'
import { UncertaintyNotice } from '../components/results/UncertaintyNotice'
import { Card } from '../components/ui/Card'
import { useMessageRequest } from '../hooks/useMessageRequest'
import { saveMessage, useHistory } from '../lib/history'

async function predictAndSave(text: string, signal: AbortSignal) {
  const prediction = await predict(text, signal)
  if (!signal.aborted) saveMessage(text, prediction)
  return prediction
}

export function Analyzer({ onConnectionProblem }: { onConnectionProblem: () => void }) {
  const { view, busy, run } = useMessageRequest(predictAndSave, onConnectionProblem)
  const { saving, stored } = useHistory()
  return (
    <>
      <PageHeader title="Analyze a message">Find the main emotion in a short English message, and see how sure the model is.</PageHeader>

      <div className="mt-8 grid items-start gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <MessageForm action="Analyze" busyAction="Analyzing" busy={busy} onSubmit={run} />
        <ResultArea
          view={view} busy={busy}
          empty={
            <>
              <p className="font-medium">Your result will appear here</p>
              <p className="mx-auto mt-2 max-w-sm text-sm text-muted">
                The model chooses between sadness, joy, love, anger, fear and surprise. It has no neutral option and ignores emoji.
              </p>
            </>
          }
        >
          {(text, prediction) => (
            <>
              <EmotionResult prediction={prediction} text={text}>
                {/* The text travels in navigation state, so it never appears in the address. */}
                <div className="mt-5 flex flex-wrap items-center justify-between gap-x-6 gap-y-2 text-sm">
                  <Link to="/explain" state={{ text }} className="inline-flex min-h-6 items-center gap-1.5 font-medium text-soft underline-offset-4 hover:text-ink hover:underline">
                    See which words led to this <ArrowRight className="size-4" aria-hidden />
                  </Link>
                  {saving && stored && (
                    <Link to="/history" className="inline-flex min-h-6 items-center text-muted underline-offset-4 hover:text-ink hover:underline">Saved in History</Link>
                  )}
                </div>
              </EmotionResult>
              <UncertaintyNotice prediction={prediction} />
              <Card title="Lead over the runner-up" hint={`How far the top score is ahead of ${prediction.runner_up}. This is not a probability.`}>
                <MarginMeter margin={prediction.confidence.margin} threshold={prediction.confidence.threshold} />
              </Card>
              <Card title="Score for each emotion" hint="The highest score wins. Scores are often below zero, which is normal.">
                <ScoreBars scores={prediction.scores} />
              </Card>
            </>
          )}
        </ResultArea>
      </div>
    </>
  )
}
