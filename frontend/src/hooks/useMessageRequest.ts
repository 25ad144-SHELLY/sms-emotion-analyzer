import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../api/client'

export type View<T> =
  | { state: 'empty' }
  | { state: 'error'; error: ApiError }
  | { state: 'result'; text: string; data: T }

/** Sends one message at a time. A newer message cancels the one before it. */
export function useMessageRequest<T>(
  send: (text: string, signal: AbortSignal) => Promise<T>,
  onConnectionProblem: () => void,
) {
  const [view, setView] = useState<View<T>>({ state: 'empty' })
  const [busy, setBusy] = useState(false)
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])

  const run = useCallback(async (text: string) => {
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    try {
      const data = await send(text, controller.signal)
      if (!controller.signal.aborted) setView({ state: 'result', text, data })
    } catch (cause) {
      if (controller.signal.aborted) return
      const error = cause instanceof ApiError ? cause : new ApiError('unexpected', 'Something went wrong.')
      setView({ state: 'error', error })
      if (error.kind === 'offline' || error.kind === 'model_unavailable') onConnectionProblem()
    } finally {
      if (request.current === controller) setBusy(false)
    }
  }, [send, onConnectionProblem])

  return { view, busy, run }
}
