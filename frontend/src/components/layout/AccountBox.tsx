import { LogOut } from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../../api/types'

export function AccountBox({ account, onLogOut }: { account: Account; onLogOut: () => Promise<void> }) {
  const [state, setState] = useState<'idle' | 'busy' | 'failed'>('idle')
  async function logOut() {
    setState('busy')
    try {
      await onLogOut() // when it works, this box is gone
    } catch {
      setState('failed')
    }
  }
  return (
    <section aria-label="Your account" className="rounded-xl border border-line bg-panel/60 px-3.5 py-3 text-sm">
      <p className="truncate font-medium" title={account.full_name}>{account.full_name}</p>
      <p className="truncate text-xs text-muted" title={account.email}>{account.email}</p>
      <button
        type="button" onClick={() => void logOut()} disabled={state === 'busy'}
        className="mt-2 inline-flex min-h-6 items-center gap-1.5 text-xs font-medium text-soft underline-offset-4 hover:text-ink hover:underline disabled:opacity-60"
      >
        <LogOut className="size-3.5" aria-hidden /> {state === 'busy' ? 'Logging out' : 'Log out'}
      </button>
      {state === 'failed' && <p role="alert" className="mt-1.5 text-xs text-danger">You are still logged in, because the server could not be reached. Try again.</p>}
    </section>
  )
}
