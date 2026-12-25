import { type ReactNode, useEffect } from 'react'

const ID = 'page-title'

/** Moves keyboard and screen reader users to the top of the page content. */
export function focusPageTitle(): void {
  document.getElementById(ID)?.focus({ preventScroll: true })
}

export function PageHeader({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} – EMOTIS`
  }, [title])
  return (
    <div>
      <h1 id={ID} tabIndex={-1} className="text-2xl font-semibold tracking-tight outline-none sm:text-3xl">{title}</h1>
      <p className="mt-2 max-w-4xl text-balance text-soft">{children}</p>
    </div>
  )
}
