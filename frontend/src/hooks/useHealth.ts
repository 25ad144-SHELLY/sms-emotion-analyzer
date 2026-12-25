import { useCallback, useEffect, useState } from 'react'
import { getHealth } from '../api/client'
import type { Health } from '../api/types'

export interface HealthState {
  state: 'checking' | 'ok' | 'unavailable' | 'offline'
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
      } catch {
        if (!controller.signal.aborted) setValue({ state: 'offline', health: null })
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
