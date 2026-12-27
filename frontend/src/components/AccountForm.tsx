import { LoaderCircle } from 'lucide-react'
import { type FormEvent, type ReactNode, useRef, useState } from 'react'
import { ApiError } from '../api/client'
import type { Account } from '../api/types'
import { Face } from './home/Face'
import { PageHeader } from './layout/PageHeader'
import { Button } from './ui/Button'
import { ErrorNotice } from './ui/ErrorNotice'
import { Field } from './ui/Field'
import { Notice } from './ui/Notice'

export interface FormField {
  /** The name the server uses in its messages. */
  name: string
  label: string
  type: 'text' | 'email' | 'password'
  autoComplete: string
  hint?: string
}

type Values = Record<string, string>

interface Props {
  title: string
  intro: string
  fields: FormField[]
  /** One message for each field that is not right yet. */
  check: (values: Values) => Record<string, string | undefined>
  action: string
  busyAction: string
  send: (values: Values) => Promise<Account>
  onEnter: (account: Account) => void
  notice?: string
  children: ReactNode
}

function Problem({ error }: { error: ApiError }) {
  if (error.kind === 'refused' || error.kind === 'invalid_input') return <Notice title={error.message}>{null}</Notice>
  const help = error.kind === 'offline' ? 'It may be starting up. What you typed is still here, so try again in a moment.'
    : error.kind === 'no_backend' ? 'It has no backend, the part that keeps the accounts. Nothing was sent anywhere.' : undefined
  return <ErrorNotice error={error} help={help} />
}

/** The form for logging in and for signing up. What is typed stays in memory and only goes to the server. */
export function AccountForm({ title, intro, fields, check, action, busyAction, send, onEnter, notice, children }: Props) {
  const [values, setValues] = useState<Values>(() => Object.fromEntries(fields.map((f) => [f.name, ''])))
  const [wrong, setWrong] = useState<Record<string, string | undefined>>({})
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const form = useRef<HTMLFormElement>(null)

  function show(problems: Record<string, string | undefined>) {
    setWrong(problems)
    const first = fields.find((f) => problems[f.name])
    if (first) form.current?.querySelector<HTMLInputElement>(`[name="${first.name}"]`)?.focus()
    return first !== undefined
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setError(null)
    if (show(check(values))) return
    setBusy(true)
    try {
      onEnter(await send(values)) // the next page replaces this one
    } catch (cause) {
      const problem = cause instanceof ApiError ? cause : new ApiError('unexpected', 'Something went wrong.')
      const [name, message] = problem.kind === 'invalid_input' ? problem.message.split(/: (.*)/s) : []
      if (!name || !message || !show({ [name]: `The server did not accept this: ${message}.` })) setError(problem)
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto grid max-w-md items-center gap-x-16 lg:max-w-none lg:grid-cols-2">
      <div className="mx-auto w-full max-w-md">
        <PageHeader title={title}>{intro}</PageHeader>
        {notice && <p role="status" className="mt-6 rounded-2xl border border-caution/30 bg-notice p-4 text-sm text-soft">{notice}</p>}
        <form ref={form} onSubmit={(e) => void submit(e)} noValidate aria-label={title} className="mt-7 space-y-5">
          {fields.map(({ name, ...field }) => (
            <Field
              key={name} name={name} {...field} required value={values[name]!} error={wrong[name]}
              autoCapitalize={field.type === 'text' ? 'words' : 'none'} spellCheck={false}
              onValue={(value) => {
                setValues((v) => ({ ...v, [name]: value }))
                setWrong((w) => ({ ...w, [name]: undefined }))
              }}
            />
          ))}
          {error && <Problem error={error} />}
          <Button type="submit" kind="primary" aria-disabled={busy} className="w-full py-3.5 text-base">
            {busy ? busyAction : action}
            {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
          </Button>
        </form>
        <p className="mt-6 text-sm text-muted">{children}</p>
      </div>
      <div className="relative mx-auto hidden w-full max-w-sm lg:block" aria-hidden>
        <div className="stage-glow absolute inset-[4%] rounded-full bg-warm opacity-35 blur-3xl" />
        <div className="relative p-[18%]"><Face mood={busy ? 'thinking' : error ? 'sadness' : 'idle'} /></div>
      </div>
    </div>
  )
}
