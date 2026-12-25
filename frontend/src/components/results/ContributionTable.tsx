import { useState } from 'react'
import type { Breakdown, Contribution } from '../../lib/contributions'
import { formatContribution } from '../../lib/text'

const FIRST = 8

function Group({ title, empty, swatch, items }: { title: string; empty: string; swatch: string; items: Contribution[] }) {
  const [all, setAll] = useState(false)
  const shown = all ? items : items.slice(0, FIRST)
  return (
    <tbody>
      <tr>
        <th scope="rowgroup" colSpan={3} className="pt-5 pb-2 text-left font-semibold">
          <span className={`mr-2.5 inline-block size-2.5 rounded-sm ${swatch}`} aria-hidden />
          {title} <span className="font-normal text-muted">({items.length})</span>
        </th>
      </tr>
      {items.length === 0 && <tr><td colSpan={3} className="border-t border-line py-3 text-muted">{empty}</td></tr>}
      {shown.map((c) => (
        <tr key={c.term} className="border-t border-line">
          <th scope="row" className="py-2.5 pr-3 text-left font-medium [overflow-wrap:anywhere]">{c.term}</th>
          <td className="px-3 text-right text-soft tabular-nums">{c.tfidf.toFixed(4)}</td>
          <td className="pl-3 text-right tabular-nums">{formatContribution(c.value)}</td>
        </tr>
      ))}
      {items.length > FIRST && (
        <tr className="border-t border-line">
          <td colSpan={3} className="py-3">
            <button type="button" onClick={() => setAll(!all)} className="font-medium text-soft underline underline-offset-4 hover:text-ink">
              {all ? 'Show fewer' : `Show all ${items.length}`}
            </button>
          </td>
        </tr>
      )}
    </tbody>
  )
}

export function ContributionTable({ parts, emotion }: { parts: Breakdown; emotion: string }) {
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">Contribution of each word or phrase to the {emotion} score</caption>
      <thead>
        <tr className="text-muted">
          <th scope="col" className="w-1/2 text-left font-normal">Word or phrase</th>
          <th scope="col" className="px-3 text-right font-normal">TF-IDF weight</th>
          <th scope="col" className="pl-3 text-right font-normal">Contribution</th>
        </tr>
      </thead>
      <Group title={`Raise the ${emotion} score`} empty={`No words raise the ${emotion} score.`} swatch="bg-raises" items={parts.raises} />
      <Group title={`Lower the ${emotion} score`} empty={`No words lower the ${emotion} score.`} swatch="bg-lowers" items={parts.lowers} />
    </table>
  )
}
