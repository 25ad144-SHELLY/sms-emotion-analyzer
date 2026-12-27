import type { Breakdown } from '../../lib/contributions'
import { strongest } from '../../lib/contributions'
import { formatContribution } from '../../lib/text'

/** Shows how one contribution is worked out, with the strongest word of this message as the example. */
export function Calculation({ parts, emotion }: { parts: Breakdown; emotion: string }) {
  const [example] = strongest(parts, 1)
  const sums = [parts.raisedBy, parts.loweredBy, parts.omitted].filter((v) => v !== 0)
  return (
    <div className="space-y-5 text-sm text-soft">
      <dl className="space-y-4">
        <div>
          <dt className="font-medium text-ink">TF-IDF weight</dt>
          <dd className="mt-1">How much a word stands out in this message, counting its letters and the pairs it forms with its neighbours. What is rare in the training messages weighs more.</dd>
        </div>
        <div>
          <dt className="font-medium text-ink">Coefficient</dt>
          <dd className="mt-1">What the model learned about those parts for one emotion, as an average. A word’s neighbours can change it a little.</dd>
        </div>
      </dl>
      {example ? (
        <>
          <div>
            <p>Weight × coefficient = contribution. For “{example.term}” and {emotion}:</p>
            <p className="mt-2 rounded-lg bg-raised px-4 py-3 text-base text-ink tabular-nums [overflow-wrap:anywhere]">
              {example.tfidf.toFixed(4)} × {formatContribution(example.value / example.tfidf)} = {formatContribution(example.value)}
            </p>
          </div>
          <div>
            <p>Starting score, plus the words that raise it, plus the words that lower it:</p>
            <p className="mt-2 rounded-lg bg-raised px-4 py-3 text-base text-ink tabular-nums">
              {[parts.start, ...sums].map((v) => `(${formatContribution(v)})`).join(' + ')} = {formatContribution(parts.final)}
            </p>
          </div>
          <p className="text-muted">Numbers are rounded to four decimals, so the last digit can differ slightly.</p>
        </>
      ) : <p>The model used no words here, so there is nothing to multiply or add.</p>}
    </div>
  )
}
