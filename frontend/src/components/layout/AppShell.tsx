import { Menu, X } from 'lucide-react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import type { Account } from '../../api/types'
import type { HealthState } from '../../hooks/useHealth'
import { focusPageTitle } from './PageHeader'
import { Logo, Sidebar } from './Sidebar'
import { WakingNotice } from './WakingNotice'

interface Props {
  health: HealthState & { recheck: () => void }
  account: Account
  onLogOut: () => Promise<void>
  children: ReactNode
}

export function AppShell({ health, account, onLogOut, children }: Props) {
  const [open, setOpen] = useState(false)
  const openButton = useRef<HTMLButtonElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    const opener = openButton.current
    closeButton.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    // The menu only exists on narrow screens, so close it if the window grows.
    const wide = window.matchMedia('(min-width: 64rem)')
    const onWide = () => wide.matches && setOpen(false)
    document.addEventListener('keydown', onKey)
    wide.addEventListener('change', onWide)
    return () => {
      document.removeEventListener('keydown', onKey)
      wide.removeEventListener('change', onWide)
      // Focus can only return once the page behind is active again.
      requestAnimationFrame(() => opener?.focus())
    }
  }, [open])

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[248px_minmax(0,1fr)]">
      <button
        type="button" onClick={focusPageTitle} inert={open}
        className="fixed top-3 left-3 z-10 -translate-y-20 rounded-lg bg-ink px-4 py-2.5 text-sm font-semibold text-canvas focus:translate-y-0"
      >
        Skip to content
      </button>
      <aside className="sticky top-0 hidden h-dvh border-r border-line/70 lg:block">
        <Sidebar health={health} account={account} onLogOut={onLogOut} onNavigate={() => {}} />
      </aside>

      {open && (
        <div role="dialog" aria-modal="true" aria-label="Menu" className="fixed inset-0 z-20 lg:hidden">
          <div className="absolute inset-0 bg-ink/50" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-line bg-canvas">
            <button ref={closeButton} type="button" onClick={() => setOpen(false)} aria-label="Close menu"
              className="absolute top-5 right-3 z-10 grid size-10 place-items-center rounded-lg text-soft hover:bg-raised">
              <X className="size-5" aria-hidden />
            </button>
            <Sidebar health={health} account={account} onLogOut={onLogOut} onNavigate={() => setOpen(false)} />
          </div>
        </div>
      )}

      <div inert={open} className="min-w-0">
        <header className="flex items-center justify-between border-b border-line/70 px-5 py-3 lg:hidden">
          <Logo />
          <button ref={openButton} type="button" onClick={() => setOpen(true)} aria-label="Open menu" aria-expanded={open}
            className="-mr-2 grid size-10 place-items-center rounded-lg text-soft hover:bg-raised">
            <Menu className="size-5" aria-hidden />
          </button>
        </header>
        <main className="mx-auto max-w-6xl px-5 py-8 sm:px-8 lg:py-12">
          {health.state === 'waking' && <WakingNotice />}
          {children}
        </main>
      </div>
    </div>
  )
}
