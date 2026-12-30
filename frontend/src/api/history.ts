import { countEmotions, type EmotionCounts, type SavedHistory } from '../lib/history'
import type { OldHistory } from '../lib/oldHistory'
import { isAccount, isImported, isRecordOfSaving, isSavedHistory } from './check'
import { checked, fail, request } from './client'
import type { Imported } from './types'

// The backend finds the user through the session cookie. No request here says whose history it means.

export async function readHistory(signal?: AbortSignal): Promise<SavedHistory> {
  const { status, body } = await request('GET', '/api/history', undefined, signal)
  if (status !== 200) return fail(status, body)
  const { saving, messages, files } = checked(body, isSavedHistory)
  const toTime = (iso: string | null | undefined) => (iso ? Date.parse(iso) : null)
  return {
    saving,
    messages: messages.map(({ created_at, received_at, analyzed_at, ...m }) => ({
      ...m,
      at: Date.parse(created_at),
      receivedAt: toTime(received_at),
      analyzedAt: toTime(analyzed_at),
    })),
    files: files.map(({ created_at, ...f }) => ({ ...f, emotions: { ...countEmotions([]), ...f.emotions }, at: Date.parse(created_at) })),
  }
}

/** Saves a file's name and totals, never its messages. The backend ignores it while saving is off. */
export async function saveFile(name: string, skipped: number, emotions: EmotionCounts): Promise<void> {
  const { status, body } = await request('POST', '/api/history/files', { name, skipped, emotions })
  if (status !== 200) fail(status, body)
  checked(body, isRecordOfSaving)
}

/** Copies results that an older version kept in this browser. Adding them twice changes nothing. */
export async function importHistory({ messages, files }: OldHistory): Promise<Imported> {
  const created_at = (at: number) => new Date(at).toISOString()
  const { status, body } = await request('POST', '/api/history/import', {
    messages: messages.map(({ text, at }) => ({ text, created_at: created_at(at) })),
    files: files.map(({ name, skipped, emotions, at }) => ({ name, skipped, emotions, created_at: created_at(at) })),
  })
  return status === 200 ? checked(body, isImported) : fail(status, body)
}

export async function setSaving(save_history: boolean): Promise<void> {
  const { status, body } = await request('PATCH', '/api/auth/me', { save_history })
  if (status !== 200) fail(status, body)
  checked(body, isAccount)
}

/** An entry that is already gone, for example because another tab removed it, is fine too. */
async function remove(path: string): Promise<void> {
  const { status, body } = await request('DELETE', path)
  if (status !== 204 && status !== 404) fail(status, body)
}
export const removeMessage = (id: string) => remove(`/api/history/messages/${encodeURIComponent(id)}`)
export const removeFile = (id: string) => remove(`/api/history/files/${encodeURIComponent(id)}`)

export async function clearHistory(): Promise<void> {
  const { status, body } = await request('DELETE', '/api/history')
  if (status !== 204) fail(status, body)
}
