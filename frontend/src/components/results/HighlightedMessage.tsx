import type { MessagePart } from '../../api/types'
import type { Breakdown } from '../../lib/contributions'
import { formatContribution } from '../../lib/text'

const STYLE = {
  raises: { line: 'decoration-raises decoration-solid', fill: 'bg-raises/30' },
  lowers: { line: 'decoration-lowers decoration-dashed', fill: 'bg-lowers/30' },
}
const SWATCH = 'rounded px-1 text-soft underline decoration-2 underline-offset-4'
/** Words with less than this share of the strongest word's effect are underlined but not filled. */
const SMALL = 0.1

/** The original message, marking the words that moved one emotion's score. */
export function HighlightedMessage({ messageParts, parts, emotion }: { messageParts: MessagePart[]; parts: Breakdown; emotion: string }) {
  const values = new Map([...parts.raises, ...parts.lowers].map((c) => [c.term, c.value]))
  const words = messageParts.map(({ text, terms }) => {
    const used = terms.filter((t) => values.has(t))
    return { text, used, effect: used.reduce((total, t) => total + values.get(t)!, 0) }
  })
  const strongest = Math.max(...words.map((w) => Math.abs(w.effect)))
  return (
    <div>
      <p className="max-h-72 overflow-y-auto text-lg leading-loose whitespace-pre-wrap [overflow-wrap:anywhere]">
        {words.map(({ text, used, effect }, i) => {
          if (used.length === 0) return <span key={i}>{text}</span>
          const direction = effect > 0 ? 'raises' : 'lowers'
          const { line, fill } = STYLE[direction]
          return (
            <mark
              key={i} title={used.map((t) => `${t}: ${formatContribution(values.get(t)!)}`).join('\n')}
              className={`rounded px-1 py-0.5 text-ink underline decoration-2 underline-offset-4 ${line} ${Math.abs(effect) >= SMALL * strongest ? fill : 'bg-transparent'}`}
            >
              {text}<span className="sr-only"> ({direction} the {emotion} score)</span>
            </mark>
          )
        })}
      </p>
      <p className="mt-3 text-sm text-muted">
        {values.size === 0 ? `No word in this message moves the ${emotion} score.` : (
          <>
            <span className={`${SWATCH} ${STYLE.raises.line} ${STYLE.raises.fill}`}>Raises</span> or{' '}
            <span className={`${SWATCH} ${STYLE.lowers.line} ${STYLE.lowers.fill}`}>lowers</span> the{' '}
            {emotion} score. An underline without colour means a small effect. A repeated word shows its total effect each time. The table below has the exact values.
          </>
        )}
      </p>
    </div>
  )
}
