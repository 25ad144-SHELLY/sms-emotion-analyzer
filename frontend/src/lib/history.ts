import { useSyncExternalStore } from 'react'
import { type Emotion, EMOTIONS, type Prediction } from '../api/types'
import { type Trust, TRUST_VIEW, trustOf } from './emotions'

export const MAX_MESSAGES = 200
export const MAX_FILES = 50
const KEY = 'emotis.history'

export interface SavedMessage {
  id: string
  at: number
  text: string
  emotion: Emotion
  trust: Trust
  margin: number
}

export type EmotionCounts = Record<Emotion, { count: number; sure: number }>

/** Totals only. The messages in a file are never saved. */
export interface SavedFile {
  id: string
  at: number
  name: string
  skipped: number
  emotions: EmotionCounts
}

export interface SavedHistory {
  saving: boolean
  /** Newest first. */
  messages: SavedMessage[]
  files: SavedFile[]
}

interface Snapshot extends SavedHistory {
  /** False when the browser refused to store the latest change. */
  stored: boolean
}

const EMPTY: Snapshot = { saving: true, messages: [], files: [], stored: true }

export function countEmotions(items: { emotion: Emotion; trust: Trust }[]): EmotionCounts {
  const counts = Object.fromEntries(EMOTIONS.map((e) => [e, { count: 0, sure: 0 }])) as EmotionCounts
  for (const { emotion, trust } of items) {
    counts[emotion].count++
    if (trust === 'confident') counts[emotion].sure++
  }
  return counts
}

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null
const isCount = (v: unknown): v is number => Number.isInteger(v) && (v as number) >= 0
const isTime = (v: unknown) => typeof v === 'number' && !Number.isNaN(new Date(v).getTime())

function isMessage(v: unknown): v is SavedMessage {
  return isRecord(v) && typeof v.id === 'string' && isTime(v.at) && typeof v.text === 'string' && Number.isFinite(v.margin)
    && EMOTIONS.includes(v.emotion as Emotion) && typeof v.trust === 'string' && Object.hasOwn(TRUST_VIEW, v.trust)
}

function isFile(v: unknown): v is SavedFile {
  if (!isRecord(v) || typeof v.id !== 'string' || !isTime(v.at) || typeof v.name !== 'string' || !isCount(v.skipped)) return false
  const { emotions } = v
  return isRecord(emotions) && EMOTIONS.every((e) => {
    const c = emotions[e]
    return isRecord(c) && isCount(c.count) && isCount(c.sure) && c.sure <= c.count
  })
}

/** Stored data can be damaged or edited, so anything that doesn't fit is left out. */
function parse(raw: string | null): SavedHistory {
  let data: unknown = null
  try {
    data = JSON.parse(raw ?? 'null')
  } catch { /* handled as empty */ }
  if (!isRecord(data)) return { saving: true, messages: [], files: [] }
  return {
    saving: data.saving !== false,
    messages: Array.isArray(data.messages) ? data.messages.filter(isMessage).slice(0, MAX_MESSAGES) : [],
    files: Array.isArray(data.files) ? data.files.filter(isFile).slice(0, MAX_FILES) : [],
  }
}

let snapshot: Snapshot | null = null
const listeners = new Set<() => void>()

function load(): Snapshot {
  try {
    return { ...parse(localStorage.getItem(KEY)), stored: true }
  } catch {
    return { ...EMPTY, stored: false }
  }
}

function read(): Snapshot {
  return (snapshot ??= load())
}

function update(change: (history: SavedHistory) => Partial<SavedHistory>): void {
  // Start from what is stored now, because another tab may have changed it. If storing failed, memory is newer.
  const { saving, messages, files } = snapshot?.stored === false ? snapshot : load()
  const next = { saving, messages, files, ...change({ saving, messages, files }) }
  let stored = true
  try {
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    stored = false
  }
  snapshot = { ...next, stored }
  listeners.forEach((listener) => listener())
}

function onOtherTab(event: StorageEvent) {
  if (event.key !== KEY && event.key !== null) return
  snapshot = null
  listeners.forEach((listener) => listener())
}

function subscribe(listener: () => void) {
  if (listeners.size === 0) {
    snapshot = snapshot?.stored === false ? snapshot : null // changes made while nothing was listening
    window.addEventListener('storage', onOtherTab)
  }
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
    if (listeners.size === 0) window.removeEventListener('storage', onOtherTab)
  }
}

export function useHistory(): Snapshot {
  return useSyncExternalStore(subscribe, read)
}

const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 10)

export function saveMessage(text: string, p: Prediction): void {
  update(({ saving, messages }) => saving ? {
    messages: [
      { id: newId(), at: Date.now(), text, emotion: p.emotion, trust: trustOf(p), margin: p.confidence.margin }, ...messages,
    ].slice(0, MAX_MESSAGES),
  } : {})
}

export function saveFile(name: string, predictions: Prediction[], skipped: number): void {
  const emotions = countEmotions(predictions.map((p) => ({ emotion: p.emotion, trust: trustOf(p) })))
  update(({ saving, files }) =>
    saving ? { files: [{ id: newId(), at: Date.now(), name, skipped, emotions }, ...files].slice(0, MAX_FILES) } : {})
}

export const setSaving = (saving: boolean) => update(() => ({ saving }))
export const removeMessage = (id: string) => update(({ messages }) => ({ messages: messages.filter((m) => m.id !== id) }))
export const removeFile = (id: string) => update(({ files }) => ({ files: files.filter((f) => f.id !== id) }))
export const clearHistory = () => update(() => ({ messages: [], files: [] }))
