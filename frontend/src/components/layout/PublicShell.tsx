import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router'
import { Logo } from './Sidebar'
import { WakingNotice } from './WakingNotice'

const LINK = 'inline-flex min-h-10 items-center rounded-lg px-3.5 text-sm font-semibold transition'

export function PublicShell({ waking, children }: { waking: boolean; children: ReactNode }) {
  const { pathname } = useLocation()
  return (
    <div className="mx-auto flex min-h-dvh max-w-6xl flex-col px-5 sm:px-8">
      <header className="flex flex-wrap items-center justify-between gap-3 py-5">
        <Link to="/" aria-label="EMOTIS, start page" className="rounded-lg"><Logo /></Link>
        <nav aria-label="Account" className="flex items-center gap-1">
          {pathname !== '/login' && <Link to="/login" className={`${LINK} text-soft hover:text-ink`}>Log in</Link>}
          {pathname !== '/signup' && <Link to="/signup" className={`${LINK} border border-line text-ink hover:border-accent/60`}>Create account</Link>}
        </nav>
      </header>
      <main className="flex-1 py-6 lg:py-10">
        {waking && <WakingNotice>It sleeps when nobody uses it, and starting can take a minute or two. You can log in as soon as it is ready.</WakingNotice>}
        {children}
      </main>
    </div>
  )
}
