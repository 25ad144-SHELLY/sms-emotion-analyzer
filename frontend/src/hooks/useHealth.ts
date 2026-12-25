import { useCallback, useEffect, useState } from 'react'
import { ApiError, getHealth } from '../api/client'
import type { Health } from '../api/types'

export interface HealthState {
  state: 'checking' | 'ok' | 'unavailable' | 'offline' | 'no_backend'
  health: Health | null
}

const INTERVAL_MS = 30_000

export function useHealth(): HealthState & { recheck: () => void } {
  const [value, setValue] = useState<HealthState>({ state: 'checking', health: null })
  const [round, setRound] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const check = async () => {
      try {
        const health = await getHealth(controller.signal)
        if (!controller.signal.aborted) setValue({ state: health.status, health })
      } catch (cause) {
        const state = cause instanceof ApiError && cause.kind === 'no_backend' ? 'no_backend' : 'offline'
        if (!controller.signal.aborted) setValue({ state, health: null })
      }
    }
    void check()
    const timer = setInterval(check, INTERVAL_MS)
    return () => {
      controller.abort()
      clearInterval(timer)
    }
  }, [round])

  return { ...value, recheck: useCallback(() => setRound((n) => n + 1), []) }
}
