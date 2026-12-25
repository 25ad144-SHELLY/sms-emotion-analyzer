import { useRef } from 'react'
import { API_URL } from '../../api/address'
import { type ApiError, duration } from '../../api/client'
import { useFocusFallback } from '../../hooks/useFocusFallback'
import type { BatchState } from '../../hooks/useBatch'
import { Button } from '../ui/Button'
import { ErrorNotice } from '../ui/ErrorNotice'

const n = (value: number) => value.toLocaleString('en')

function helpFor(error: ApiError): string | undefined {
  if (error.kind === 'offline') return `${API_URL ? 'Wait a minute' : 'Start it from the project folder'}, then continue. Finished results are kept.`
  if (error.kind === 'rate_limited') return `The backend is still too busy. Wait ${duration(error.retryAfter)}, then continue. Finished results are kept.`
}

function RunContent({ batch }: { batch: BatchState }) {
  const { run, valid } = batch
  const total = valid.length
  const done = run.results.size + run.rejected.size
  if (run.state === 'ready') {
    return (
      <Button kind="primary" disabled={total === 0} onClick={() => void batch.start()}>
        Analyze {n(total)} {total === 1 ? 'message' : 'messages'}
      </Button>
    )
  }
  if (run.state === 'done') return <p role="status" className="sr-only">Finished. {n(done)} messages processed.</p>
  const running = run.state === 'running'
  return (
    <div className="space-y-6">
      {run.error && <ErrorNotice error={run.error} help={helpFor(run.error)} />}
      <section className="rounded-2xl border border-line bg-panel p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="font-semibold"><span role="status">{run.waiting !== null ? 'Waiting for the backend' : running ? 'Analyzing messages' : run.state === 'stopped' ? 'Canceled' : 'Paused'}</span></h2>
            <p className="mt-1 text-sm text-muted tabular-nums">{n(done)} of {n(total)} done</p>
            {run.waiting !== null && <p className="mt-1 text-sm text-soft">It limits how fast files can be analyzed. This continues by itself in about {duration(run.waiting)}.</p>}
          </div>
          {running
            ? <Button onClick={batch.cancel}>Cancel</Button>
            : <Button kind="primary" onClick={() => void batch.start()}>Continue</Button>}
        </div>
        <div role="progressbar" aria-label="Messages analyzed" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done} className="mt-5 h-2 overflow-hidden rounded-full bg-raised">
          <div className={`h-full rounded-full transition-[width] duration-300 ${running ? 'bg-accent' : 'bg-muted'}`} style={{ width: `${(done / total) * 100}%` }} />
        </div>
      </section>
    </div>
  )
}

export function RunPanel({ batch }: { batch: BatchState }) {
  const box = useRef<HTMLDivElement>(null)
  useFocusFallback(batch.run.state, () => box.current)
  return <div ref={box} tabIndex={-1} className="outline-none"><RunContent batch={batch} /></div>
}
