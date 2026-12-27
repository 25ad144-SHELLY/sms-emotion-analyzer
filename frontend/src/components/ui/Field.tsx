import { Eye, EyeOff } from 'lucide-react'
import { type InputHTMLAttributes, useId, useState } from 'react'

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'id' | 'onChange' | 'value'> & {
  label: string
  value: string
  onValue: (value: string) => void
  error?: string
  hint?: string
}

const BOX = 'w-full rounded-xl border bg-panel px-4 py-3 outline-none transition-colors'

/** A labelled text box. A password can be shown while typing it. */
export function Field({ label, value, onValue, error, hint, type = 'text', ...input }: Props) {
  const id = useId()
  const [shown, setShown] = useState(false)
  const isPassword = type === 'password'
  const note = error ?? hint
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-soft">{label}</label>
      <div className="relative mt-1.5">
        <input
          {...input} id={id} value={value} onChange={(e) => onValue(e.target.value)} type={isPassword && shown ? 'text' : type}
          aria-invalid={error !== undefined} aria-describedby={note ? `${id}-note` : undefined}
          className={`${BOX} ${isPassword ? 'pr-13' : ''} ${error ? 'border-danger' : 'border-line focus:border-accent'}`}
        />
        {isPassword && (
          <button
            type="button" onClick={() => setShown(!shown)} aria-pressed={shown} aria-label={`Show ${label.toLowerCase()}`}
            className="absolute inset-y-1 right-1 grid w-11 place-items-center rounded-lg text-muted hover:text-ink"
          >
            {shown ? <EyeOff className="size-5" aria-hidden /> : <Eye className="size-5" aria-hidden />}
          </button>
        )}
      </div>
      {note && <p id={`${id}-note`} className={`mt-1.5 text-sm ${error ? 'font-medium text-danger' : 'text-muted'}`}>{note}</p>}
    </div>
  )
}
