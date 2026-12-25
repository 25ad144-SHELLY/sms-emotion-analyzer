import { CircleAlert } from 'lucide-react'
import type { ReactNode } from 'react'

/** An alert box. With a title it reports an error; without one it is a milder warning. */
export function Notice({ title, children }: { title?: string; children: ReactNode }) {
  if (!title) return <p role="alert" className="rounded-2xl border border-caution/30 bg-caution/8 p-5 text-sm text-soft">{children}</p>
  return (
    <div role="alert" className="flex gap-3 rounded-2xl border border-danger/35 bg-danger/8 p-5">
      <CircleAlert className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden />
      <div>
        <p className="font-semibold">{title}</p>
        {children}
      </div>
    </div>
  )
}
