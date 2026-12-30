import type { Prediction } from '../src/api/types'
import { trustOf } from '../src/lib/emotions'
import { countEmotions, type SavedFile, type SavedHistory, type SavedMessage } from '../src/lib/history'
import { ana, json } from './fixtures'

export const message = (i: number, extra: Partial<SavedMessage> = {}): SavedMessage => ({
  id: `m${i}`, at: Date.now() - i * 1000, receivedAt: null, analyzedAt: null,
  text: `message ${i}`, emotion: 'joy', trust: 'confident', margin: 1.5, ...extra,
})
export const savedFile = (extra: Partial<SavedFile> = {}): SavedFile =>
  ({ id: 'f1', at: Date.now(), name: 'week.csv', skipped: 1, emotions: { ...countEmotions([]), fear: { count: 10, sure: 9 } }, ...extra })

interface Sent { method: string; path: string; body: any }

/** One user's history on a stand-in for the backend. The real rules are tested in backend/tests/test_history.py. */
export function historyServer(start: Partial<SavedHistory> = {}) {
  const server = {
    saving: true, messages: [] as SavedMessage[], files: [] as SavedFile[], ...start,
    sent: [] as Sent[],
    /** Answers instead of the normal reply, for one method and path. */
    override: {} as Record<string, () => Response | Promise<Response>>,
    /** What /api/predict does besides answering. */
    remember(text: string, p: Prediction) {
      if (!server.saving) return
      server.messages = [{
        id: `new${count++}`, at: Date.now(),
        receivedAt: p.received_at ? Date.parse(p.received_at) : null,
        analyzedAt: p.analyzed_at ? Date.parse(p.analyzed_at) : null,
        text, emotion: p.emotion, trust: trustOf(p), margin: p.confidence.margin,
      }, ...server.messages.filter((m) => m.text.trim() !== text.trim())].slice(0, 200)
    },
    /** Undefined for paths that have nothing to do with the history. */
    async answer(path: string, init: RequestInit = {}): Promise<Response | undefined> {
      const method = init.method ?? 'GET'
      const [, , api, kind, id] = path.split('/')
      if (api !== 'history' && !(path === '/api/auth/me' && method === 'PATCH')) return undefined
      const body = init.body ? JSON.parse(init.body as string) : null
      server.sent.push({ method, path, body })
      const other = server.override[`${method} ${path}`]
      if (other) return other()
      const isoMessage = ({ at, receivedAt, analyzedAt, ...rest }: SavedMessage) => ({
        ...rest,
        created_at: new Date(at).toISOString(),
        received_at: receivedAt === null ? null : new Date(receivedAt).toISOString(),
        analyzed_at: analyzedAt === null ? null : new Date(analyzedAt).toISOString(),
      })
      const isoFile = ({ at, ...rest }: SavedFile) => ({ ...rest, created_at: new Date(at).toISOString() })
      if (method === 'GET') return json({ saving: server.saving, messages: server.messages.map(isoMessage), files: server.files.map(isoFile) })
      if (method === 'PATCH') return json({ ...ana, save_history: server.saving = body.save_history })
      if (kind === 'files' && method === 'POST') {
        if (server.saving) {
          server.files = [{ id: `new${count++}`, at: Date.now(), ...body },
            ...server.files.filter((f) => f.name !== body.name || JSON.stringify(f.emotions) !== JSON.stringify(body.emotions))]
        }
        return json({ saved: server.saving })
      }
      if (kind === 'import') {
        const texts = new Set(server.messages.map((m) => m.text))
        const fresh = body.messages.filter((m: { text: string }) => !texts.has(m.text))
        server.messages.push(...fresh.map((m: { text: string; created_at: string }) => message(0, { id: `new${count++}`, text: m.text, at: Date.parse(m.created_at) })))
        server.files.push(...body.files.map(({ created_at, ...f }: any) => ({ ...f, id: `new${count++}`, at: Date.parse(created_at) })))
        return json({ messages: fresh.length, files: body.files.length })
      }
      if (kind === 'messages') server.messages = server.messages.filter((m) => m.id !== id)
      else if (kind === 'files') server.files = server.files.filter((f) => f.id !== id)
      else Object.assign(server, { messages: [], files: [] })
      return new Response(null, { status: 204 })
    },
  }
  return server
}
let count = 0
