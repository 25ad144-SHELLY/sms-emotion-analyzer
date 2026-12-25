import { type ReactNode, useEffect, useRef } from 'react'
import type { Prediction } from '../../api/types'
import type { View } from '../../hooks/useMessageRequest'
import { EMOTION_VIEW, TRUST_VIEW, trustOf } from '../../lib/emotions'
import { ErrorNotice } from '../ui/ErrorNotice'

interface Props<T> {
  view: View<T>
  busy: boolean
  empty: ReactNode
  children: (text: string, data: T) => ReactNode
}

function announcement(p: Prediction): string {
  const { lead, badge } = TRUST_VIEW[trustOf(p)]
  return `${lead}: ${EMOTION_VIEW[p.emotion].label}. ${badge}.`
}

export function ResultArea<T extends Prediction>({ view, busy, empty, children }: Props<T>) {
  const area = useRef<HTMLDivElement>(null)

  // On narrow screens the result is below the form, so bring it into view.
  useEffect(() => {
    if (view.state === 'empty' || window.matchMedia('(min-width: 64rem)').matches) return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    area.current?.scrollIntoView({ block: 'start', behavior: still ? 'auto' : 'smooth' })
  }, [view])

  return (
    <div ref={area} aria-busy={busy} className={`min-w-0 scroll-mt-5 space-y-6 transition-opacity ${busy ? 'opacity-60' : ''}`}>
      <p role="status" className="sr-only">{!busy && view.state === 'result' && announcement(view.data)}</p>
      {view.state === 'empty' && (
        <div className="grid min-h-72 place-items-center rounded-2xl border border-dashed border-line p-8 text-center">
          <div>{empty}</div>
        </div>
      )}
      {view.state === 'error' && <ErrorNotice error={view.error} />}
      {view.state === 'result' && children(view.text, view.data)}
    </div>
  )
}
