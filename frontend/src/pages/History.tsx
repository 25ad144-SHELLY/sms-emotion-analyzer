import { useState } from 'react'
import { Link } from 'react-router'
import { HistoryStatus } from '../components/history/HistoryStatus'
import { OldHistoryCard } from '../components/history/OldHistoryCard'
import { PageHeader } from '../components/layout/PageHeader'
import { ResultTable } from '../components/results/ResultTable'
import { byDate, type Order, SortSelect } from '../components/results/SortSelect'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import { useFocusFallback } from '../hooks/useFocusFallback'
import type { HistoryState } from '../hooks/useHistory'
import { MAX_FILES, MAX_MESSAGES, type SavedFile } from '../lib/history'
import { totals } from '../lib/summary'
import { formatTime } from '../lib/text'

const n = (value: number) => value.toLocaleString('en')

function FileRow({ file, onRemove }: { file: SavedFile; onRemove: (id: string) => void }) {
  const { count, sure } = totals(file.emotions)
  return (
    <li className="flex items-start justify-between gap-4 border-t border-line py-3 first:border-0">
      <div className="min-w-0">
        <p className="truncate font-medium">{file.name}</p>
        <p className="mt-0.5 text-muted">
          {formatTime(file.at)}. {n(count)} analyzed, {n(count - sure)} unsure{file.skipped > 0 && `, ${n(file.skipped)} skipped`}
        </p>
      </div>
      <button
        type="button" onClick={() => onRemove(file.id)} aria-label={`Remove: ${file.name}`}
        className="min-h-6 shrink-0 text-xs font-medium text-muted underline-offset-4 hover:text-ink hover:underline"
      >
        Remove
      </button>
    </li>
  )
}

export function History({ history }: { history: HistoryState }) {
  const { saved, changeError } = history
  const { saving, messages, files } = saved ?? { saving: true, messages: [], files: [] }
  const [confirming, setConfirming] = useState(false)
  const [messageOrder, setMessageOrder] = useState<Order>('newest')
  const [fileOrder, setFileOrder] = useState<Order>('newest')
  const [busy, setBusy] = useState(false)
  const empty = messages.length + files.length === 0
  async function during(change: Promise<void>) {
    setBusy(true)
    await change
    setBusy(false)
  }
  useFocusFallback(`${messages.length} ${files.length} ${confirming}`, () =>
    document.getElementById('clear-history') ?? document.getElementById('page-title'))
  return (
    <>
      <PageHeader title="History">
        The latest {MAX_MESSAGES} messages from the Analyzer and totals for the latest {MAX_FILES} files. Analyzing the same message or file again updates its entry.
      </PageHeader>
      <div className="mt-8 space-y-6">
        <HistoryStatus history={history} />
        {saved && (
          <>
            <section aria-label="Privacy" className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-line bg-panel p-5 sm:px-6">
              <div>
                <label className="flex min-h-6 items-center gap-2.5 font-medium">
                  <input type="checkbox" checked={saving} aria-disabled={busy} onChange={(e) => { if (!busy) void during(history.setSaving(e.target.checked)) }} className="size-4 accent-accent" />
                  Save new results
                </label>
                <p className="mt-1.5 max-w-xl text-sm text-muted">
                  Saved in your account, so you see it wherever you log in. Other users can’t see it, but whoever runs the EMOTIS server can.
                </p>
              </div>
              {!empty && !confirming && <Button id="clear-history" onClick={() => setConfirming(true)}>Clear history</Button>}
              {!empty && confirming && (
                <div role="group" aria-label="Clear history" className="flex flex-wrap items-center gap-3 text-sm">
                  <p>Delete everything? This can’t be undone.</p>
                  <Button autoFocus onClick={() => setConfirming(false)}>Keep</Button>
                  <Button kind="danger" disabled={busy} onClick={() => void during(history.clear()).then(() => setConfirming(false))}>Delete all</Button>
                </div>
              )}
            </section>
            {changeError && (
              <Notice title="The change was not made">
                <p className="mt-1 text-sm text-soft">{changeError.message} Please try again.</p>
              </Notice>
            )}
            <OldHistoryCard onImported={() => void history.refresh()} />
            {empty && (
              <div className="grid min-h-72 place-items-center rounded-2xl border border-dashed border-line p-8 text-center">
                <div>
                  <p className="font-medium">Nothing saved yet</p>
                  <p className="mx-auto mt-2 max-w-sm text-sm text-muted">
                    {saving ? 'Messages you analyze will appear here.' : 'Saving is off, so new results will not appear here.'}
                  </p>
                  {saving && <Link to="/analyze" className="mt-5 inline-flex min-h-6 items-center text-sm font-medium text-soft underline underline-offset-4 hover:text-ink">Analyze a message</Link>}
                </div>
              </div>
            )}
            {messages.length > 0 && (
              <Card title="Messages">
                <ResultTable
                  items={byDate(messages, messageOrder).map((m) => ({
                    ...m, label: formatTime(m.at), receivedAt: m.receivedAt, analyzedAt: m.analyzedAt,
                  }))}
                  labelTitle="Time" labelWidth="w-32" onRemove={(id) => void history.removeMessage(id)}
                  search controls={<SortSelect label="Sort messages" value={messageOrder} onChange={setMessageOrder} />}
                />
              </Card>
            )}
            {files.length > 0 && (
              <Card title="Files" hint="Only the file name and totals are kept, never the messages.">
                {files.length > 1 && <SortSelect label="Sort files" value={fileOrder} onChange={setFileOrder} />}
                <ul className={`text-sm ${files.length > 1 ? 'mt-3' : '-mt-3'}`}>{byDate(files, fileOrder).map((f) => <FileRow key={f.id} file={f} onRemove={(id) => void history.removeFile(id)} />)}</ul>
              </Card>
            )}
          </>
        )}
      </div>
    </>
  )
}
