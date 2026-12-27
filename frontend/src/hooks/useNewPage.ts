import { useEffect, useRef } from 'react'
import { useLocation } from 'react-router'
import { focusPageTitle } from '../components/layout/PageHeader'

/** Starts every new page at its top, for the eyes and for the keyboard. Opening the app moves nothing. */
export function useNewPage(): string {
  const { pathname } = useLocation()
  const shown = useRef(pathname)
  useEffect(() => {
    if (shown.current === pathname) return
    shown.current = pathname
    window.scrollTo(0, 0)
    // After the phone menu has given focus back to its button.
    requestAnimationFrame(() => {
      // Someone quick may already be typing on the new page.
      if (!document.activeElement?.matches('input, textarea, select')) focusPageTitle()
    })
  }, [pathname])
  return pathname
}
