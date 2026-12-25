import { useState } from 'react'
import { Link } from 'react-router'
import { PageHeader } from '../components/layout/PageHeader'
import { ResultTable } from '../components/results/ResultTable'
import { byDate, type Order, SortSelect } from '../components/results/SortSelect'
import { Button } from '../components/ui/Button'
import { Card } from '../components/ui/Card'
import { Notice } from '../components/ui/Notice'
import { useFocusFallback } from '../hooks/useFocusFallback'
import { clearHistory, MAX_FILES, MAX_MESSAGES, removeFile, removeMessage, type SavedFile, setSaving, useHistory } from '../lib/history'
import { totals } from '../lib/summary'
import { formatTime } from '../lib/text'

const n = (value: number) => value.toLocaleString('en')

function FileRow({ file }: { file: SavedFile }) {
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
        type="button" onClick={() => removeFile(file.id)} aria-label={`Remove: ${file.name}`}
        className="min-h-6 shrink-0 text-xs font-medium text-muted underline-offset-4 hover:text-ink hover:underline"
      >
        Remove
      </button>
    </li>
  )
}

export function History() {
  const { saving, messages, files, stored } = useHistory()
  const [confirming, setConfirming] = useState(false)
  const [messageOrder, setMessageOrder] = useState<Order>('newest')
  const [fileOrder, setFileOrder] = useState<Order>('newest')
  const empty = messages.length + files.length === 0
  useFocusFallback(`${messages.length} ${files.length} ${confirming}`, () =>
    document.getElementById('clear-history') ?? document.getElementById('page-title'))
  return (
    <>
      <PageHeader title="History">
        The latest {MAX_MESSAGES} messages from the Analyzer and totals for the latest {MAX_FILES} files. Analyzing the same message or file again updates its entry.
      </PageHeader>
      <div className="mt-8 space-y-6">
        <section aria-label="Privacy" className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-line bg-panel p-5 sm:px-6">
          <div>
            <label className="flex min-h-6 items-center gap-2.5 font-medium">
              <input type="checkbox" checked={saving} onChange={(e) => setSaving(e.target.checked)} className="size-4 accent-accent" />
              Save new results
            </label>
            <p className="mt-1.5 max-w-xl text-sm text-muted">
              Saved only in this browser, as readable text. Anyone who uses this browser profile can open it.
            </p>
          </div>
          {!empty && !confirming && <Button id="clear-history" onClick={() => setConfirming(true)}>Clear history</Button>}
          {!empty && confirming && (
            <div role="group" aria-label="Clear history" className="flex flex-wrap items-center gap-3 text-sm">
              <p>Delete everything? This can’t be undone.</p>
              <Button autoFocus onClick={() => setConfirming(false)}>Keep</Button>
              <Button kind="danger" onClick={() => { clearHistory(); setConfirming(false) }}>Delete all</Button>
            </div>
          )}
        </section>
        {!stored && (
          <Notice>
            This browser could not store the latest change. What you see here may be different after you reload the page.
          </Notice>
        )}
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
              items={byDate(messages, messageOrder).map((m) => ({ ...m, label: formatTime(m.at) }))}
              labelTitle="Time" labelWidth="w-32" onRemove={removeMessage}
              search controls={<SortSelect label="Sort messages" value={messageOrder} onChange={setMessageOrder} />}
            />
          </Card>
        )}
        {files.length > 0 && (
          <Card title="Files" hint="Only the file name and totals are kept, never the messages.">
            {files.length > 1 && <SortSelect label="Sort files" value={fileOrder} onChange={setFileOrder} />}
            <ul className={`text-sm ${files.length > 1 ? 'mt-3' : '-mt-3'}`}>{byDate(files, fileOrder).map((f) => <FileRow key={f.id} file={f} />)}</ul>
          </Card>
        )}
      </div>
    </>
  )
}
