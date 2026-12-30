import { Download, FileText } from 'lucide-react'
import { BatchSummary } from '../components/batch/BatchSummary'
import { FileDrop } from '../components/batch/FileDrop'
import { FileSetup } from '../components/batch/FileSetup'
import { RunPanel } from '../components/batch/RunPanel'
import { PageHeader } from '../components/layout/PageHeader'
import { ResultTable } from '../components/results/ResultTable'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import { PrivacyNote } from '../components/ui/PrivacyNote'
import { useFocusFallback } from '../hooks/useFocusFallback'
import type { BatchState } from '../hooks/useBatch'
import { buildCsv, download } from '../lib/csv'
import { trustOf } from '../lib/emotions'
import { buildReport } from '../lib/report'
import { formatLocalTimestamp } from '../lib/text'

export function Batch({ batch }: { batch: BatchState }) {
  const { source, names, rows, run, unsaved } = batch
  useFocusFallback(source, () => document.getElementById(source ? 'file-name' : 'page-title'))
  const skipped = rows.flatMap((r) => {
    const reason = r.problem ?? run.rejected.get(r.row)
    return reason ? [{ row: r.row, reason }] : []
  })

  const items = rows.flatMap((r) => {
    const p = run.results.get(r.row)
    return p ? [{
      id: String(r.row), label: String(r.row), text: r.text, emotion: p.emotion, trust: trustOf(p),
      margin: p.confidence.margin, analyzedAt: p.analyzed_at,
    }] : []
  })
  const firstReceived = [...run.results.values()].find((p) => p.received_at !== null)?.received_at ?? null
  const batchReceived = formatLocalTimestamp(firstReceived)

  const baseName = source?.name.replace(/\.csv$/i, '')
  function save() {
    download(`${baseName}-emotions.csv`, buildCsv(names, rows, run.results, run.rejected))
  }
  function saveReport() {
    if (!source) return
    download(`${baseName}-summary.html`, buildReport({
      name: source.name, column: names[source.column] ?? '', sample: source.sample,
      rowCount: rows.length, predictions: [...run.results.values()], skipped, at: new Date(),
    }), 'text/html')
  }

  return (
    <>
      <PageHeader title="Analyze a file">
        Find the main emotion in every message of a CSV file. Messages go only to the EMOTIS backend. History keeps the file’s name and totals, never its messages.
      </PageHeader>
      <PrivacyNote file className="mt-4" />
      <div className="mt-8 space-y-6">
        {!source ? <FileDrop error={batch.fileError} reading={batch.reading} onFile={batch.open} /> : (
          <>
            <FileSetup key={source.name} batch={batch} />
            <RunPanel batch={batch} />
            {unsaved && (
              <Notice title="This file is not in your history">
                <p className="mt-1 text-sm text-soft">The results below are complete, but saving the totals failed. {unsaved.error.message}</p>
                <Button className="mt-3" onClick={unsaved.again}>Save again</Button>
              </Notice>
            )}
            {run.results.size > 0 && (
              <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
                <Button kind={run.state === 'done' ? 'primary' : 'secondary'} disabled={run.state === 'running'} onClick={save}><Download className="size-4" aria-hidden /> Download results</Button>
                <Button disabled={run.state === 'running'} onClick={saveReport}><FileText className="size-4" aria-hidden /> Download summary</Button>
                <p className="text-sm text-muted">{run.state === 'done' ? 'Results: your original columns plus the answers. Summary: totals and skipped rows, without any messages.'
                    : run.state === 'running' ? 'Available when the analysis finishes or you cancel it.'
                      : 'Includes every row. Unfinished ones are marked “Not analyzed”.'}</p>
              </div>
            )}
            {run.results.size > 0 && (
              <>
                <BatchSummary predictions={[...run.results.values()]} skipped={skipped.length} />
                <Card title="Results" hint={batchReceived ? `Received: ${batchReceived}` : undefined}>
                  <ResultTable key={`${source.name}-${source.column}`} items={items} labelTitle="Row" labelWidth="w-14" />
                </Card>
              </>
            )}
            {skipped.length > 0 && (
              <details className="rounded-2xl border border-line bg-panel p-5 text-sm sm:px-6">
                <summary className="min-h-6 cursor-pointer font-semibold">Skipped rows ({skipped.length.toLocaleString('en')})</summary>
                <ul className="mt-4 max-h-64 space-y-2 overflow-y-auto text-soft">
                  {skipped.map(({ row, reason }) => <li key={row}><span className="text-ink tabular-nums">Row {row}</span>: {reason}</li>)}
                </ul>
              </details>
            )}
          </>
        )}
      </div>
    </>
  )
}
