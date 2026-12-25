import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { type Emotion, EMOTIONS } from '../../api/types'
import { EMOTION_VIEW, type Trust, TRUST_VIEW } from '../../lib/emotions'
import { formatScore } from '../../lib/text'
import { Button } from '../ui/Button'

const PAGE = 25
const ACTION = 'inline-flex min-h-6 items-center font-medium text-muted underline-offset-4 hover:text-ink hover:underline'

export interface ResultItem {
  id: string
  /** What the first column shows: a row number or a time. */
  label: string
  text: string
  emotion: Emotion
  trust: Trust
  margin: number
}

interface Props {
  items: ResultItem[]
  labelTitle: string
  labelWidth: string
  onRemove?: (id: string) => void
}

export function EmotionTag({ emotion, trust }: { emotion: Emotion; trust: Trust }) {
  return (
    <>
      <span className="flex items-center gap-2 font-medium">
        <span className="size-2.5 shrink-0 rounded-sm" style={{ backgroundColor: EMOTION_VIEW[emotion].color }} aria-hidden />
        {EMOTION_VIEW[emotion].label}
      </span>
      <span className={`mt-0.5 block text-xs ${trust === 'confident' ? 'text-muted' : 'text-caution'}`}>{TRUST_VIEW[trust].badge}</span>
    </>
  )
}

export function ResultTable({ items, labelTitle, labelWidth, onRemove }: Props) {
  const [emotion, setEmotion] = useState<Emotion | 'all'>('all')
  const [unsureOnly, setUnsureOnly] = useState(false)
  const [page, setPage] = useState(0)

  // After a removal, move to the next row's button so that several can be removed in turn.
  const box = useRef<HTMLDivElement>(null)
  const removedAt = useRef<number | null>(null)
  useEffect(() => {
    if (removedAt.current === null) return
    const buttons = box.current?.querySelectorAll<HTMLElement>('[data-remove]') ?? []
    buttons[Math.min(removedAt.current, buttons.length - 1)]?.focus()
    removedAt.current = null
  }, [items])

  const found = items.filter((i) => (emotion === 'all' || i.emotion === emotion) && !(unsureOnly && i.trust === 'confident'))
  const last = Math.max(0, Math.ceil(found.length / PAGE) - 1)
  const at = Math.min(page, last)
  const shown = found.slice(at * PAGE, (at + 1) * PAGE)

  return (
    <div ref={box}>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3 text-sm">
        <label className="flex items-center gap-2.5 text-soft">
          Emotion
          <select
            value={emotion} onChange={(e) => { setEmotion(e.target.value as Emotion | 'all'); setPage(0) }}
            className="rounded-lg border border-line bg-raised px-3 py-2 text-ink"
          >
            <option value="all">All</option>
            {EMOTIONS.map((e) => <option key={e} value={e}>{EMOTION_VIEW[e].label}</option>)}
          </select>
        </label>
        <label className="flex min-h-6 items-center gap-2.5 text-soft">
          <input type="checkbox" checked={unsureOnly} className="size-4 accent-violet" onChange={(e) => { setUnsureOnly(e.target.checked); setPage(0) }} />
          Only those needing a second look
        </label>
      </div>
      {shown.length === 0 ? (
        <p className="mt-6 text-sm text-muted">No messages match these filters.</p>
      ) : (
        <table className="mt-5 w-full table-fixed text-sm">
          <caption className="sr-only">Results for each message</caption>
          <thead>
            <tr className="text-left text-muted">
              <th scope="col" className={`hidden pb-2 font-normal sm:table-cell ${labelWidth}`}>{labelTitle}</th>
              <th scope="col" className="pb-2 font-normal">Message</th>
              <th scope="col" className="w-32 pb-2 pl-4 font-normal sm:w-44">Emotion</th>
              <th scope="col" className="hidden w-20 pb-2 text-right font-normal md:table-cell">Lead</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((i, index) => (
              <tr key={i.id} className="border-t border-line align-top">
                <td className="hidden py-3 text-muted tabular-nums sm:table-cell">{i.label}</td>
                <td className="py-3">
                  <p className="line-clamp-2 [overflow-wrap:anywhere]">{i.text}</p>
                  <p className="flex gap-4 text-xs">
                    <Link to="/explain" state={{ text: i.text }} aria-label={`Explain: ${i.text}`} className={ACTION}>Explain</Link>
                    {onRemove && (
                      <button
                        type="button" data-remove aria-label={`Remove: ${i.text}`} className={ACTION}
                        onClick={() => { removedAt.current = index; onRemove(i.id) }}
                      >
                        Remove
                      </button>
                    )}
                  </p>
                </td>
                <td className="py-3 pl-4"><EmotionTag emotion={i.emotion} trust={i.trust} /></td>
                <td className="hidden py-3 text-right tabular-nums md:table-cell">{formatScore(i.margin)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {last > 0 && (
        <div className="mt-5 flex items-center justify-between gap-4 text-sm">
          <Button disabled={at === 0} onClick={() => setPage(at - 1)}>Previous</Button>
          <p className="text-muted tabular-nums">Page {at + 1} of {last + 1}</p>
          <Button disabled={at === last} onClick={() => setPage(at + 1)}>Next</Button>
        </div>
      )}
    </div>
  )
}
