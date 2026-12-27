import { API_URL, HOSTED, NO_BACKEND } from './address'
import { isBatchResponse, isExplanation, isHealth, isPrediction } from './check'
import { pause } from '../lib/pause'
import type { Explanation, Health, Prediction } from './types'

export type ApiErrorKind = 'offline' | 'no_backend' | 'model_unavailable' | 'accounts_unavailable' | 'logged_out' | 'refused' | 'forbidden' | 'invalid_input' | 'rate_limited' | 'incompatible' | 'unexpected'

export class ApiError extends Error {
  readonly kind: ApiErrorKind
  /** Seconds to wait before trying again, for "rate_limited". */
  readonly retryAfter: number

  constructor(kind: ApiErrorKind, message: string, retryAfter = 0) {
    super(message)
    this.name = 'ApiError'
    this.kind = kind
    this.retryAfter = retryAfter
  }
}

/** A hosted backend may be asleep. Render says waking takes about a minute, and then the model still has to load. */
const TIMEOUT_MS = HOSTED ? 120_000 : 15_000
const RETRY_MS = 5_000

/** Retry-After is a number of seconds or a date. Without a usable one, a full minute is safe. */
function secondsToWait(header: string | null): number {
  if (header && /^\d+$/.test(header.trim())) return Number(header)
  const date = Date.parse(header ?? '')
  return Number.isNaN(date) ? 60 : Math.max(0, Math.ceil((date - Date.now()) / 1000))
}

export const duration = (seconds: number) =>
  seconds > 90 ? `${Math.ceil(seconds / 60)} minutes` : `${seconds} ${seconds === 1 ? 'second' : 'seconds'}`

interface Reply { status: number; body: unknown }

/** While a hosted backend wakes up, its host may refuse requests or answer with a page of its own, so those are repeated. */
async function send(path: string, init: RequestInit = {}): Promise<Reply> {
  if (NO_BACKEND) throw new ApiError('no_backend', 'No backend is connected.')
  const timeout = AbortSignal.timeout(TIMEOUT_MS)
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout
  for (;;) {
    try {
      return await attempt(path, { ...init, signal })
    } catch (cause) {
      if (init.signal?.aborted) throw cause // cancelled on purpose; callers ignore it
      const mayBeWaking = HOSTED && navigator.onLine && cause instanceof ApiError && cause.kind === 'offline'
      if (!mayBeWaking || timeout.aborted) throw cause
      await pause(RETRY_MS, signal).catch(() => { throw init.signal?.aborted ? init.signal.reason : cause })
    }
  }
}

async function attempt(path: string, init: RequestInit): Promise<Reply> {
  let response: Response
  let text: string
  try {
    response = await fetch(API_URL + path, init)
    text = await response.text()
  } catch {
    throw new ApiError('offline', 'The backend did not respond.')
  }
  if (response.status === 429) { // checked first, because a proxy in front of the backend may not answer in JSON
    const seconds = secondsToWait(response.headers.get('Retry-After'))
    throw new ApiError('rate_limited', `Too many requests were sent in a short time. Try again in ${duration(seconds)}.`, seconds)
  }
  if (response.status === 204) return { status: 204, body: null }
  try {
    return { status: response.status, body: JSON.parse(text) }
  } catch {
    // The backend always answers in JSON, so anything else comes from the proxy in front of it.
    throw new ApiError('offline', 'The backend is not reachable.')
  }
}

function errorPart(body: unknown, part: 'code' | 'message'): string | undefined {
  const value = (body as { error?: Record<string, unknown> } | null)?.error?.[part]
  return typeof value === 'string' ? value : undefined
}

const loggedOutListeners = new Set<() => void>()

/** Calls the listener when the backend says that the session is over. Returns a function that stops it. */
export function onLoggedOut(listener: () => void): () => void {
  loggedOutListeners.add(listener)
  return () => void loggedOutListeners.delete(listener)
}

/** Turns an answer that is not a success into an error. */
export function fail(status: number, body: unknown): never {
  const code = errorPart(body, 'code')
  const message = errorPart(body, 'message')
  if (code === 'not_authenticated') {
    loggedOutListeners.forEach((listener) => listener())
    throw new ApiError('logged_out', 'Please log in again.')
  }
  if ((code === 'wrong_credentials' || code === 'email_taken') && message) throw new ApiError('refused', message)
  if (code === 'forbidden_origin') throw new ApiError('forbidden', 'The backend does not accept requests from this address.')
  if (code === 'accounts_unavailable' || code === 'database_unavailable') throw new ApiError('accounts_unavailable', 'The accounts are not available.')
  if (status === 503) throw new ApiError('model_unavailable', 'The model is not loaded.')
  if (status === 422) throw new ApiError('invalid_input', message ?? 'The message was not accepted.')
  throw new ApiError('unexpected', 'Something went wrong in the backend.')
}

export function checked<T>(body: unknown, isValid: (body: unknown) => body is T): T {
  if (!isValid(body)) throw new ApiError('incompatible', 'The backend sent an answer this website does not understand.')
  return body
}

/** The extra header proves that a request comes from this website, because other websites are not allowed to add it. */
export function request(method: 'GET' | 'POST' | 'PATCH' | 'DELETE', path: string, payload?: unknown, signal?: AbortSignal): Promise<Reply> {
  if (method === 'GET') return send(path, { signal })
  const headers: Record<string, string> = { 'X-EMOTIS-Request': '1' }
  if (payload === undefined) return send(path, { method, headers, signal })
  return send(path, { method, headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal })
}

async function post<T>(path: string, payload: unknown, isValid: (body: unknown) => body is T, signal?: AbortSignal): Promise<T> {
  const { status, body } = await request('POST', path, payload, signal)
  return status === 200 ? checked(body, isValid) : fail(status, body)
}

export function predict(text: string, signal?: AbortSignal): Promise<Prediction> {
  return post('/api/predict', { text }, isPrediction, signal)
}

/** Predicts up to 100 messages and returns the results in the same order. */
export async function predictBatch(texts: string[], signal?: AbortSignal): Promise<Prediction[]> {
  const { results } = await post('/api/batch-predict', { texts }, isBatchResponse, signal)
  if (results.length !== texts.length || results.some((r, i) => r.index !== i)) {
    throw new ApiError('unexpected', 'The backend returned an incomplete batch.')
  }
  return results
}

/** Asks for every term, so the contributions on screen always add up to the score. */
export function explain(text: string, signal?: AbortSignal): Promise<Explanation> {
  return post('/api/explain', { text, top_n: null }, isExplanation, signal)
}

/** Resolves for both 200 and 503, because the backend describes its own state in each. */
export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const { status, body } = await send('/api/health', { signal })
  if (status !== 200 && status !== 503) throw new ApiError('unexpected', 'The health check failed.')
  return checked(body, isHealth)
}
