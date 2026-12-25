import type { Breakdown } from '../../lib/contributions'
import { formatContribution } from '../../lib/text'

/** Starting score + words = final score, for one emotion. */
export function ScoreSum({ parts, omittedTerms }: { parts: Breakdown; omittedTerms: number }) {
  const rows = [
    { label: 'Starting score (intercept)', note: 'the same for every message', value: parts.start },
    { label: 'Words that raise it', value: parts.raisedBy, swatch: 'bg-raises' },
    { label: 'Words that lower it', value: parts.loweredBy, swatch: 'bg-lowers' },
    ...(omittedTerms > 0 ? [{ label: `${omittedTerms} more words, not listed`, value: parts.omitted }] : []),
  ]
  return (
    <dl className="text-sm">
      {rows.map(({ label, note, value, swatch }) => (
        <div key={label} className="flex items-baseline justify-between gap-4 py-2">
          <dt className="text-soft">
            {swatch && <span className={`mr-2.5 inline-block size-2.5 rounded-sm ${swatch}`} aria-hidden />}
            {label}{note && <span className="text-muted">, {note}</span>}
          </dt>
          <dd className="tabular-nums">{formatContribution(value)}</dd>
        </div>
      ))}
      <div className="mt-2 flex items-baseline justify-between gap-4 border-t border-line pt-4">
        <dt className="font-semibold">Final model score</dt>
        <dd className="text-2xl font-semibold tracking-tight tabular-nums">{formatContribution(parts.final)}</dd>
      </div>
    </dl>
  )
}
