import { useEffect, useRef } from 'react'

/**
 * When a focused button or row disappears, the browser drops focus and keyboard users start again from the top.
 * After `key` changes, this puts lost focus on the element that `find` returns.
 */
export function useFocusFallback(key: unknown, find: () => HTMLElement | null | undefined): void {
  const last = useRef(key)
  useEffect(() => {
    if (last.current === key) return
    last.current = key
    if (!document.activeElement || document.activeElement === document.body) find()?.focus()
  })
}
