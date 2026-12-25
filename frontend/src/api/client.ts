import { API_URL, NO_BACKEND } from './address'
import { isBatchResponse, isExplanation, isHealth, isPrediction } from './check'
import { pause } from '../lib/pause'
import type { Explanation, Health, Prediction } from './types'

export type ApiErrorKind = 'offline' | 'no_backend' | 'model_unavailable' | 'invalid_input' | 'rate_limited' | 'incompatible' | 'unexpected'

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
const TIMEOUT_MS = API_URL ? 120_000 : 15_000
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
      const mayBeWaking = API_URL !== '' && navigator.onLine && cause instanceof ApiError && cause.kind === 'offline'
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
  try {
    return { status: response.status, body: JSON.parse(text) }
  } catch {
    // The backend always answers in JSON, so anything else comes from the proxy in front of it.
    throw new ApiError('offline', 'The backend is not reachable.')
  }
}

function errorMessage(body: unknown): string | undefined {
  const message = (body as { error?: { message?: unknown } } | null)?.error?.message
  return typeof message === 'string' ? message : undefined
}

function checked<T>(body: unknown, isValid: (body: unknown) => body is T): T {
  if (!isValid(body)) throw new ApiError('incompatible', 'The backend sent an answer this website does not understand.')
  return body
}

async function post<T>(path: string, payload: unknown, isValid: (body: unknown) => body is T, signal?: AbortSignal): Promise<T> {
  const { status, body } = await send(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })
  if (status === 200) return checked(body, isValid)
  if (status === 503) throw new ApiError('model_unavailable', 'The model is not loaded.')
  if (status === 422) throw new ApiError('invalid_input', errorMessage(body) ?? 'The message was not accepted.')
  throw new ApiError('unexpected', 'Something went wrong in the backend.')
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
