import { MAX_TEXT_CHARS, SIX_EMOTIONS } from '../api/types'
import { isCount, isRecord } from './guards'
import { countEmotions, MAX_FILES, MAX_MESSAGES, type SavedFile, type SavedMessage } from './history'
import { charCount, isBlank } from './text'

/** Where EMOTIS kept the history before there were accounts, and before neutral. It is only read or deleted now, never written. */
const KEY = 'emotis.history'
const MAX_COUNT = 1_000_000

export interface OldHistory {
  messages: Pick<SavedMessage, 'text' | 'at'>[]
  files: Omit<SavedFile, 'id'>[]
}

const isTime = (v: unknown) => typeof v === 'number' && v >= Date.UTC(2000, 0, 2) && v < Date.UTC(2100, 0)
const isAmount = (v: unknown) => isCount(v) && v <= MAX_COUNT

function isMessage(v: unknown): v is SavedMessage {
  return isRecord(v) && isTime(v.at) && typeof v.text === 'string' && !isBlank(v.text) && charCount(v.text) <= MAX_TEXT_CHARS
}

function isFile(v: unknown): v is SavedFile {
  if (!isRecord(v) || !isTime(v.at) || typeof v.name !== 'string' || v.name === '' || charCount(v.name) > 255 || !isAmount(v.skipped)) return false
  const { emotions } = v
  return isRecord(emotions) && SIX_EMOTIONS.every((e) => {
    const c = emotions[e]
    return isRecord(c) && isAmount(c.count) && isCount(c.sure) && c.sure <= (c.count as number)
  })
}

/** Null when there is nothing usable. Damaged entries are left out, because one would make the backend refuse them all. */
export function readOldHistory(): OldHistory | null {
  let data: unknown = null
  try {
    data = JSON.parse(localStorage.getItem(KEY) ?? 'null')
  } catch { /* damaged or blocked, so handled as empty */ }
  if (!isRecord(data)) return null
  const messages = Array.isArray(data.messages) ? data.messages.filter(isMessage).slice(0, MAX_MESSAGES) : []
  const files = Array.isArray(data.files) ? data.files.filter(isFile).slice(0, MAX_FILES) : []
  if (messages.length + files.length === 0) return null
  return {
    messages: messages.map(({ text, at }) => ({ text, at })),
    files: files.map(({ name, at, skipped, emotions }) => ({
      name, at, skipped,
      emotions: { ...countEmotions([]), ...Object.fromEntries(SIX_EMOTIONS.map((e) => [e, { count: emotions[e].count, sure: emotions[e].sure }])) },
    })),
  }
}

export const deleteOldHistory = () => localStorage.removeItem(KEY)
