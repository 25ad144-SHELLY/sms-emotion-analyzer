import type { ReactNode } from 'react'
import type { Prediction } from '../../api/types'
import { EMOTION_VIEW, TRUST_VIEW, trustOf } from '../../lib/emotions'
import { formatLocalTimestamp } from '../../lib/text'

export function EmotionResult({ prediction, text, children }: { prediction: Prediction; text: string; children?: ReactNode }) {
  const { label, color, icon: Icon } = EMOTION_VIEW[prediction.emotion]
  const { lead, badge, style } = TRUST_VIEW[trustOf(prediction)]
  const received = formatLocalTimestamp(prediction.received_at)
  const analyzed = formatLocalTimestamp(prediction.analyzed_at)
  return (
    <section className="rounded-2xl border border-line bg-linear-to-br from-warm/25 via-panel via-55% to-panel p-5 sm:p-7">
      <div className="flex items-start justify-between gap-4">
        <p className="text-sm text-soft">{lead}</p>
        <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${style}`}>{badge}</span>
      </div>
      <div className="mt-3 flex items-center gap-4">
        <span className="grid size-14 shrink-0 place-items-center rounded-2xl" style={{ backgroundColor: `${color}2e` }}>
          <Icon className="size-7" style={{ color }} aria-hidden />
        </span>
        <h2 className="text-4xl font-semibold tracking-tight sm:text-5xl">{label}</h2>
      </div>
      <blockquote className="mt-6 line-clamp-3 border-l-2 border-line pl-4 text-soft [overflow-wrap:anywhere]">{text}</blockquote>
      {(received || analyzed) && (
        <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted tabular-nums">
          {received && <span>Received: {received}</span>}
          {analyzed && <span>Analyzed: {analyzed}</span>}
        </p>
      )}
      {children}
    </section>
  )
}
