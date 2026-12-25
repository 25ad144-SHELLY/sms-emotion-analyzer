import { useCallback, useEffect, useState } from 'react'
import { API_URL } from '../api/address'
import { ApiError, getHealth } from '../api/client'
import type { Health } from '../api/types'

export interface HealthState {
  state: 'checking' | 'waking' | 'ok' | 'unavailable' | 'offline' | 'no_backend'
  health: Health | null
}

const INTERVAL_MS = 30_000
/** A hosted backend that takes longer than this to answer is probably asleep. */
const SLOW_MS = 4_000

export function useHealth(): HealthState & { recheck: () => void } {
  const [value, setValue] = useState<HealthState>({ state: 'checking', health: null })
  const [round, setRound] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    let slow: ReturnType<typeof setTimeout> | undefined
    let gaveUp = false // once it is known to be offline, later checks do not claim it is waking up
    const check = async () => {
      slow = setTimeout(() => {
        if (API_URL && !gaveUp) setValue({ state: 'waking', health: null })
      }, SLOW_MS)
      try {
        const health = await getHealth(controller.signal)
        gaveUp = false
        if (!controller.signal.aborted) setValue({ state: health.status, health })
      } catch (cause) {
        const state = cause instanceof ApiError && cause.kind === 'no_backend' ? 'no_backend' : 'offline'
        gaveUp = true
        if (!controller.signal.aborted) setValue({ state, health: null })
      }
      clearTimeout(slow)
      if (!controller.signal.aborted) timer = setTimeout(check, INTERVAL_MS)
    }
    void check()
    return () => {
      controller.abort()
      clearTimeout(timer)
      clearTimeout(slow)
    }
  }, [round])

  return { ...value, recheck: useCallback(() => setRound((n) => n + 1), []) }
}
