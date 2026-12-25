import { ArrowRight, LoaderCircle } from 'lucide-react'
import { type FormEvent, type KeyboardEvent, useState } from 'react'
import { MAX_TEXT_CHARS } from '../api/types'
import { charCount, isBlank } from '../lib/text'

const EXAMPLES = [
  "I'm so angry you forgot again!",
  "I'm not happy about this",
  'I feel nervous but excited about tomorrow',
  'Meeting moved to 5pm tomorrow',
]

interface Props {
  initialText?: string
  action: string
  busyAction: string
  busy: boolean
  onSubmit: (text: string) => void
}

export function MessageForm({ initialText = '', action, busyAction, busy, onSubmit }: Props) {
  const [text, setText] = useState(initialText)
  const count = charCount(text)
  const tooLong = count > MAX_TEXT_CHARS
  const canSubmit = !busy && !tooLong && !isBlank(text)

  function submit(event: FormEvent) {
    event.preventDefault()
    if (canSubmit) onSubmit(text)
  }

  function submitWithKeyboard(event: KeyboardEvent) {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && canSubmit) {
      event.preventDefault()
      onSubmit(text)
    }
  }

  return (
    <form onSubmit={submit} className="lg:sticky lg:top-12">
      <div className={`rounded-2xl border bg-panel transition-colors ${tooLong ? 'border-danger' : 'border-line focus-within:border-violet'}`}>
        <label htmlFor="message" className="block px-5 pt-4 text-sm font-medium text-soft">Message</label>
        <textarea
          id="message" rows={5} value={text} onChange={(e) => setText(e.target.value)} onKeyDown={submitWithKeyboard}
          placeholder="Type or paste a message" aria-invalid={tooLong} aria-describedby="message-count"
          className="block w-full resize-none bg-transparent px-5 pt-2 pb-4 text-lg leading-relaxed outline-none placeholder:text-muted"
        />
        <div className="flex items-center justify-between gap-3 border-t border-line px-5 py-3.5">
          <p id="message-count" className={`text-sm tabular-nums ${tooLong ? 'font-medium text-danger' : 'text-muted'}`}>
            {count.toLocaleString('en')} / {MAX_TEXT_CHARS.toLocaleString('en')}{tooLong && ', too long'}
          </p>
          <button
            type="submit" disabled={!canSubmit}
            className="flex items-center gap-2 rounded-lg bg-linear-to-r from-[#6f5ee6] to-[#3f72dc] px-4 py-2.5 text-sm font-semibold text-white transition hover:brightness-110 disabled:cursor-not-allowed disabled:bg-raised disabled:bg-none disabled:text-muted"
          >
            {busy ? busyAction : action}
            {busy ? <LoaderCircle className="size-4 animate-spin" aria-hidden /> : <ArrowRight className="size-4" aria-hidden />}
          </button>
        </div>
      </div>
      <p className="mt-6 text-sm text-muted">Try an example</p>
      <ul className="mt-3 flex flex-wrap gap-2">
        {EXAMPLES.map((example) => (
          <li key={example}>
            <button
              type="button" onClick={() => { setText(example); onSubmit(example) }}
              className="rounded-lg border border-line px-3 py-2 text-left text-sm text-soft transition-colors hover:border-violet/60 hover:text-ink"
            >
              {example}
            </button>
          </li>
        ))}
      </ul>
    </form>
  )
}
