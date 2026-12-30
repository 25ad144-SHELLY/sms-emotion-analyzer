import { type ReactNode, useEffect, useRef, useState } from 'react'
import type { Emotion } from '../../api/types'
import { countTrust, EMOTION_VIEW, listedEmotions, type Trust, TRUST_VIEW } from '../../lib/emotions'
import { formatLocalTimestamp, formatScore, searchable } from '../../lib/text'
import { Button } from '../ui/Button'
import { ExplainLink } from './ExplainLink'
import { StatusFilter } from './StatusFilter'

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
  receivedAt?: string | number | null
  analyzedAt?: string | number | null
}

interface Props {
  items: ResultItem[]
  labelTitle: string
  labelWidth: string
  /** Adds a search box. */
  search?: boolean
  /** More controls beside the filters. */
  controls?: ReactNode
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

export function ResultTable({ items, labelTitle, labelWidth, search = false, controls, onRemove }: Props) {
  const [emotion, setEmotion] = useState<Emotion | 'all'>('all')
  const [statuses, setStatuses] = useState<ReadonlySet<Trust>>(new Set())
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)

  // After a removal, move to the next row's button so that several can be removed in turn.
  const emotionBox = useRef<HTMLSelectElement>(null)
  const box = useRef<HTMLDivElement>(null)
  const removedAt = useRef<number | null>(null)
  useEffect(() => {
    if (removedAt.current === null) return
    const buttons = box.current?.querySelectorAll<HTMLElement>('[data-remove]') ?? []
    buttons[Math.min(removedAt.current, buttons.length - 1)]?.focus()
    removedAt.current = null
  }, [items])

  const wanted = searchable(query.trim())
  const matching = items.filter((i) => (emotion === 'all' || i.emotion === emotion) && (!wanted || searchable(i.text).includes(wanted)))
  const found = matching.filter((i) => statuses.size === 0 || statuses.has(i.trust))
  const filtered = emotion !== 'all' || statuses.size > 0 || wanted !== ''
  const last = Math.max(0, Math.ceil(found.length / PAGE) - 1)
  const at = Math.min(page, last)
  const shown = found.slice(at * PAGE, (at + 1) * PAGE)

  return (
    <div ref={box}>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3 text-sm">
        {search && (
          <input
            type="search" value={query} aria-label="Search messages" placeholder="Search messages" autoComplete="off" spellCheck={false}
            onChange={(e) => { setQuery(e.target.value); setPage(0) }}
            className="w-full rounded-lg border border-line bg-panel px-3 py-2 text-ink placeholder:text-muted sm:w-64"
          />
        )}
        <label className="flex items-center gap-2.5 text-soft">
          Emotion
          <select
            ref={emotionBox} value={emotion} onChange={(e) => { setEmotion(e.target.value as Emotion | 'all'); setPage(0) }}
            className="rounded-lg border border-line bg-panel px-3 py-2 text-ink"
          >
            <option value="all">All</option>
            {listedEmotions(emotion === 'neutral' || items.some((i) => i.emotion === 'neutral')).map((e) => <option key={e} value={e}>{EMOTION_VIEW[e].label}</option>)}
          </select>
        </label>
        {controls}
        <StatusFilter chosen={statuses} counts={countTrust(matching)} onChange={(chosen) => { setStatuses(chosen); setPage(0) }} />
      </div>
      <p role="status" className="mt-4 text-sm text-muted empty:hidden">
        {filtered && `${found.length.toLocaleString('en')} of ${items.length.toLocaleString('en')} messages`}
      </p>
      {shown.length === 0 ? (
        <div className="mt-5 text-sm">
          <p className="mb-4 text-muted">No messages match these filters.</p>
          <Button onClick={() => { setEmotion('all'); setStatuses(new Set()); setQuery(''); setPage(0); emotionBox.current?.focus() }}>Clear filters</Button>
        </div>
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
                  <p className="flex flex-wrap items-center gap-x-4 text-xs">
                    <ExplainLink text={i.text} label={`Explain: ${i.text}`} className={ACTION}>Explain</ExplainLink>
                    {onRemove && (
                      <button
                        type="button" data-remove aria-label={`Remove: ${i.text}`} className={ACTION}
                        onClick={() => { removedAt.current = index; onRemove(i.id) }}
                      >
                        Remove
                      </button>
                    )}
                    <span className="text-muted tabular-nums sm:hidden">{labelTitle}: {i.label}</span>
                  </p>
                  {(i.receivedAt != null || i.analyzedAt != null) && (
                    <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-muted tabular-nums">
                      {formatLocalTimestamp(i.receivedAt) && <span>Received: {formatLocalTimestamp(i.receivedAt)}</span>}
                      {formatLocalTimestamp(i.analyzedAt) && <span>Analyzed: {formatLocalTimestamp(i.analyzedAt)}</span>}
                    </p>
                  )}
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
