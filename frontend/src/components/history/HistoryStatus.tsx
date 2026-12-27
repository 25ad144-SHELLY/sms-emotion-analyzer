import { LoaderCircle } from 'lucide-react'
import { HOSTED } from '../../api/address'
import type { HistoryState } from '../../hooks/useHistory'
import { Button } from '../ui/Button'
import { ErrorNotice } from '../ui/ErrorNotice'

/** Says that the history is loading, or that it could not be loaded. Shows nothing when all is well. */
export function HistoryStatus({ history: { saved, loadError, retry } }: { history: HistoryState }) {
  if (!loadError) {
    return saved ? null : (
      <p role="status" className="flex items-center gap-3 py-8 text-soft">
        <LoaderCircle className="size-5 animate-spin text-muted" aria-hidden /> Loading your history
      </p>
    )
  }
  if (saved) {
    return (
      <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-caution/30 bg-notice p-5 text-sm text-soft">
        <p>Your history could not be updated, so this may be out of date.</p>
        <Button onClick={retry}>Try again</Button>
      </div>
    )
  }
  return (
    <div>
      <ErrorNotice error={loadError} help={loadError.kind === 'offline' ? `Your history is kept there. ${HOSTED ? 'Wait a minute' : 'Start it from the project folder'}, then try again.` : undefined} />
      <Button kind="primary" className="mt-5" onClick={retry}>Try again</Button>
    </div>
  )
}
