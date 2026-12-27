import { LoaderCircle } from 'lucide-react'
import type { ReactNode } from 'react'

/** A free host stops the backend when nobody uses it, so the first visitor has to wait for it to start. */
export function WakingNotice({ children }: { children?: ReactNode }) {
  return (
    <div role="status" className="mb-8 flex gap-3 rounded-2xl border border-caution/30 bg-notice p-5 text-sm">
      <LoaderCircle className="mt-0.5 size-5 shrink-0 text-muted motion-safe:animate-spin" aria-hidden />
      <div>
        <p className="font-semibold">The backend is waking up</p>
        <p className="mt-1 text-soft">{children ?? 'It sleeps when nobody uses it, and starting can take a minute or two. Anything you analyze now is sent as soon as it is ready.'}</p>
      </div>
    </div>
  )
}
