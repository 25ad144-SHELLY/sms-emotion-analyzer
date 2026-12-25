/** The words the backend reports as unknown, plus the cleaned text it scored. */
export function UnusedWords({ tokens, modelInput }: { tokens: string[]; modelInput: string }) {
  const unique = [...new Set(tokens)]
  return (
    <div className="space-y-5 text-sm">
      <div>
        <p className="text-muted">Text after cleaning</p>
        <p className="mt-1.5 text-soft [overflow-wrap:anywhere]">{modelInput || 'Nothing was left after cleaning.'}</p>
      </div>
      <div>
        <p className="text-muted">Unknown words</p>
        {unique.length === 0 ? (
          <p className="mt-1.5 text-soft">None</p>
        ) : (
          <ul className="mt-2 flex max-h-40 flex-wrap gap-2 overflow-y-auto">
            {unique.map((t) => <li key={t} className="rounded-md bg-raised px-2.5 py-1 [overflow-wrap:anywhere]">{t}</li>)}
          </ul>
        )}
      </div>
      <p className="text-muted">
        The model never learned the unknown words, so they have no effect. It also skips emoji and very common words, such
        as “I”, “so” and “not”.
      </p>
    </div>
  )
}
