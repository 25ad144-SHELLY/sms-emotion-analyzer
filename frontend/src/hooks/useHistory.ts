import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router'
import { ApiError } from '../api/client'
import * as api from '../api/history'
import type { EmotionCounts, SavedHistory } from '../lib/history'
import { forgetPassedMessages } from '../lib/passedMessages'

const asError = (cause: unknown) => (cause instanceof ApiError ? cause : new ApiError('unexpected', 'Something went wrong.'))
const PAGES = ['/history', '/dashboard']

/**
 * The logged-in user's history, as the backend has it. It lives in memory only and goes away with the user's app.
 * It is read again after every change, on the pages that show it, and on coming back to the window.
 */
export function useHistory() {
  const [saved, setSaved] = useState<SavedHistory | null>(null)
  const [loadError, setLoadError] = useState<ApiError | null>(null)
  const [changeError, setChangeError] = useState<ApiError | null>(null)
  const reading = useRef<AbortController | null>(null)
  const { pathname } = useLocation()
  const page = PAGES.includes(pathname) ? pathname : ''

  const refresh = useCallback(async () => {
    reading.current?.abort() // its answer could be older than the latest change
    const controller = new AbortController()
    reading.current = controller
    try {
      const next = await api.readHistory(controller.signal)
      if (controller.signal.aborted) return
      setSaved(next)
      setLoadError(null)
    } catch (cause) {
      if (!controller.signal.aborted) setLoadError(asError(cause))
    }
  }, [])

  useEffect(() => {
    setChangeError(null)
    void refresh()
    return () => reading.current?.abort()
  }, [refresh, page])
  useEffect(() => {
    const again = () => void refresh()
    window.addEventListener('focus', again)
    return () => window.removeEventListener('focus', again)
  }, [refresh])

  /** Shows a change only after the backend has made it. */
  const change = useCallback(async (send: () => Promise<void>, result: (h: SavedHistory) => Partial<SavedHistory>) => {
    setChangeError(null)
    try {
      await send()
    } catch (cause) {
      return setChangeError(asError(cause))
    }
    setSaved((h) => h && { ...h, ...result(h) })
    void refresh()
  }, [refresh])

  return {
    saved, loadError, changeError, refresh,
    retry: useCallback(() => {
      setLoadError(null)
      void refresh()
    }, [refresh]),
    saveFile: useCallback(async (name: string, skipped: number, emotions: EmotionCounts) => {
      await api.saveFile(name, skipped, emotions)
      void refresh()
    }, [refresh]),
    setSaving: useCallback((saving: boolean) => change(() => api.setSaving(saving), () => ({ saving })), [change]),
    removeMessage: useCallback((id: string) =>
      change(() => api.removeMessage(id), ({ messages }) => ({ messages: messages.filter((m) => m.id !== id) })), [change]),
    removeFile: useCallback((id: string) =>
      change(() => api.removeFile(id), ({ files }) => ({ files: files.filter((f) => f.id !== id) })), [change]),
    clear: useCallback(() => change(async () => {
      await api.clearHistory()
      forgetPassedMessages()
    }, () => ({ messages: [], files: [] })), [change]),
  }
}

export type HistoryState = ReturnType<typeof useHistory>
