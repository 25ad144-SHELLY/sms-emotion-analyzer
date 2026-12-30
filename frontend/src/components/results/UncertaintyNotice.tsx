import { TriangleAlert } from 'lucide-react'
import type { Prediction } from '../../api/types'
import { doubts } from '../../lib/emotions'

export function UncertaintyNotice({ prediction }: { prediction: Prediction }) {
  const list = doubts(prediction)
  if (list.length === 0) return null
  return (
    <ul className="space-y-4 rounded-2xl border border-caution/30 bg-notice p-5">
      {list.map(({ title, detail }) => (
        <li key={title} className="flex gap-3">
          <TriangleAlert className="mt-0.5 size-5 shrink-0 text-caution" aria-hidden />
          <div>
            <p className="font-semibold">{title}</p>
            <p className="mt-1 text-sm text-soft">{detail}</p>
          </div>
        </li>
      ))}
    </ul>
  )
}
