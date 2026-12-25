export type Order = 'newest' | 'oldest'

export function byDate<T extends { at: number }>(items: T[], order: Order): T[] {
  return items.toSorted((a, b) => (order === 'newest' ? b.at - a.at : a.at - b.at))
}

export function SortSelect({ label, value, onChange }: { label: string; value: Order; onChange: (order: Order) => void }) {
  return (
    <select
      aria-label={label} value={value} onChange={(e) => onChange(e.target.value as Order)}
      className="rounded-lg border border-line bg-raised px-3 py-2 text-sm text-ink"
    >
      <option value="newest">Newest first</option>
      <option value="oldest">Oldest first</option>
    </select>
  )
}
