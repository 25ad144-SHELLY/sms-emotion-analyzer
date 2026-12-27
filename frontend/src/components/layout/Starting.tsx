import { LoaderCircle } from 'lucide-react'
import type { ApiError } from '../../api/client'
import { Button } from '../ui/Button'
import { ErrorNotice } from '../ui/ErrorNotice'
import { Logo } from './Sidebar'
import { WakingNotice } from './WakingNotice'

/** Shown while the server is asked who is logged in, or when it could not say. */
export function Starting({ waking, error, onRetry }: { waking: boolean; error: ApiError | null; onRetry: () => void }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center px-5 py-10">
      <div className="mb-8"><Logo /></div>
      {error ? (
        <>
          <h1 className="sr-only">EMOTIS could not start</h1>
          <ErrorNotice error={error} help={error.kind === 'offline' ? 'EMOTIS needs it to log you in.' : undefined} />
          <Button kind="primary" className="mt-5 self-start" onClick={onRetry}>Try again</Button>
        </>
      ) : waking ? (
        <WakingNotice>It sleeps when nobody uses it, and starting can take a minute or two. This page opens as soon as it is ready.</WakingNotice>
      ) : (
        <p role="status" className="flex items-center gap-3 text-soft">
          <LoaderCircle className="size-5 animate-spin text-muted" aria-hidden /> Opening EMOTIS
        </p>
      )}
    </main>
  )
}
