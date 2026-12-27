import { useCallback, useEffect, useRef, useState } from 'react'
import { getMe } from '../api/auth'
import { ApiError, onLoggedOut } from '../api/client'
import type { Account } from '../api/types'
import { forgetPassedMessages } from '../lib/passedMessages'

export type AuthState =
  | { status: 'checking' }
  | { status: 'failed'; error: ApiError }
  | { status: 'out'; why: 'visitor' | 'expired' | 'left' }
  | { status: 'in'; account: Account }

/**
 * Who is logged in, according to the server. Nothing about it is stored in the browser, so a refresh asks again.
 * Coming back to the window asks too, because someone may have logged in or out in another tab.
 */
export function useAuth() {
  const [state, setState] = useState<AuthState>({ status: 'checking' })
  const current = useRef(state)
  const asking = useRef<AbortController | null>(null)

  const change = useCallback((next: AuthState) => {
    asking.current?.abort() // an answer that is still on its way is older than this
    const before = current.current
    if (before.status === 'in' && !(next.status === 'in' && next.account.id === before.account.id)) forgetPassedMessages()
    current.current = next
    setState(next)
  }, [])

  const ask = useCallback(async (quietly: boolean) => {
    asking.current?.abort()
    const controller = new AbortController()
    asking.current = controller
    if (!quietly) setState(current.current = { status: 'checking' })
    try {
      const account = await getMe(controller.signal)
      if (controller.signal.aborted) return
      const was = current.current
      if (account) change({ status: 'in', account })
      else if (was.status !== 'out') change({ status: 'out', why: was.status === 'in' ? 'expired' : 'visitor' })
    } catch (cause) {
      if (controller.signal.aborted || quietly) return
      const error = cause instanceof ApiError ? cause : new ApiError('unexpected', 'Something went wrong.')
      // The copy on GitHub Pages without a backend still shows its welcome page.
      change(error.kind === 'no_backend' ? { status: 'out', why: 'visitor' } : { status: 'failed', error })
    }
  }, [change])

  useEffect(() => {
    void ask(false)
    const again = () => {
      if (current.current.status === 'in' || current.current.status === 'out') void ask(true)
    }
    const expired = () => {
      if (current.current.status === 'in') change({ status: 'out', why: 'expired' })
    }
    window.addEventListener('focus', again)
    const stop = onLoggedOut(expired)
    return () => {
      asking.current?.abort()
      window.removeEventListener('focus', again)
      stop()
    }
  }, [ask, change])

  return {
    state,
    retry: useCallback(() => void ask(false), [ask]),
    enter: useCallback((account: Account) => change({ status: 'in', account }), [change]),
    leave: useCallback(() => change({ status: 'out', why: 'left' }), [change]),
  }
}
