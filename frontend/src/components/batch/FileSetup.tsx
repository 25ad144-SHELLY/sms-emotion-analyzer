import { FileSpreadsheet } from 'lucide-react'
import { useState } from 'react'
import type { BatchState } from '../../hooks/useBatch'
import { Button } from '../ui/Button'

const SHORT = 5
const LONG = 25
const n = (value: number) => value.toLocaleString('en')

export function FileSetup({ batch }: { batch: BatchState }) {
  const { source, names, rows, valid, run } = batch
  const [more, setMore] = useState(false)
  if (!source) return null
  const running = run.state === 'running'
  const skipped = rows.length - valid.length
  return (
    <section className="rounded-2xl border border-line bg-panel p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <FileSpreadsheet className="size-6 shrink-0 text-violet" aria-hidden />
        <div className="min-w-0 flex-1">
          <h2 id="file-name" tabIndex={-1} className="truncate font-semibold outline-none">{source.name}</h2>
          <p className="text-sm text-muted">
            {n(valid.length)} {valid.length === 1 ? 'message' : 'messages'} to analyze{skipped > 0 && `, ${n(skipped)} to skip`}
          </p>
        </div>
        <Button onClick={batch.reset}>{running ? 'Stop and change file' : 'Change file'}</Button>
      </div>

      <div className="mt-6 grid gap-6 border-t border-line pt-6 md:grid-cols-[minmax(0,16rem)_minmax(0,1fr)]">
        <div className="space-y-4">
          <div>
            <label htmlFor="column" className="text-sm font-medium text-soft">Message column</label>
            <select
              id="column" value={source.column} disabled={running} onChange={(e) => batch.configure({ column: Number(e.target.value) })}
              className="mt-2 block w-full rounded-lg border border-line bg-raised px-3 py-2.5 text-sm disabled:opacity-45"
            >
              {names.map((name, i) => <option key={i} value={i}>{name}</option>)}
            </select>
          </div>
          <label className="flex min-h-6 items-center gap-2.5 text-sm text-soft">
            <input
              type="checkbox" checked={source.hasHeader} disabled={running} className="size-4 accent-violet"
              onChange={(e) => batch.configure({ hasHeader: e.target.checked })}
            />
            The first row holds column names
          </label>
        </div>
        <div className="min-w-0">
          <p className="text-sm font-medium text-soft">First rows</p>
          {valid.length === 0 ? (
            <p className="mt-2 text-sm text-muted">There are no messages to analyze in this column. Choose another one.</p>
          ) : (
            <>
              <ol className={`mt-2 divide-y divide-line text-sm ${more ? 'max-h-80 overflow-y-auto' : ''}`} tabIndex={more ? 0 : undefined} aria-label="First rows">
                {rows.slice(0, more ? LONG : SHORT).map((r) => (
                  <li key={r.row} className="flex gap-4 py-2">
                    <span className="w-14 shrink-0 text-muted tabular-nums">Row {n(r.row)}</span>
                    <span className="min-w-0">
                      {r.text.trim() && <span className="line-clamp-2 [overflow-wrap:anywhere]">{r.text}</span>}
                      {r.problem && <span className="block text-caution">Will be skipped: {r.problem}</span>}
                    </span>
                  </li>
                ))}
              </ol>
              {rows.length > SHORT && (
                <button type="button" aria-expanded={more} onClick={() => setMore(!more)} className="mt-2 min-h-6 text-sm font-medium text-soft underline-offset-4 hover:text-ink hover:underline">
                  {more ? 'Show fewer' : `Show the first ${n(Math.min(LONG, rows.length))} rows`}
                </button>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  )
}
