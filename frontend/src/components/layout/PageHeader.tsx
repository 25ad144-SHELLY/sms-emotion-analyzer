import { type ReactNode, useEffect } from 'react'

const ID = 'page-title'

/** Moves keyboard and screen reader users to the top of the page content. */
export function focusPageTitle(): void {
  document.getElementById(ID)?.focus({ preventScroll: true })
}

export function PageHeader({ title, large = false, children }: { title: string; large?: boolean; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} – EMOTIS`
  }, [title])
  return (
    <div>
      <h1 id={ID} tabIndex={-1} className={`font-semibold tracking-tight outline-none ${large ? 'text-4xl text-balance sm:text-5xl' : 'text-2xl sm:text-3xl'}`}>{title}</h1>
      <p className={large ? 'mt-4 max-w-xl text-lg text-soft' : 'mt-2 max-w-4xl text-balance text-soft'}>{children}</p>
    </div>
  )
}
