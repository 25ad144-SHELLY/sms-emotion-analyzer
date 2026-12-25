import { expect, test, vi } from 'vitest'
import { duration, getHealth, predict } from '../src/api/client'
import { charCount, formatScore, isBlank } from '../src/lib/text'
import { happy, json } from './fixtures'

const stub = (reply: () => Promise<Response>) => {
  const fetch = vi.fn((_url: string, _init?: RequestInit) => reply())
  vi.stubGlobal('fetch', fetch)
  return fetch
}

test('sends the message in the body, never in the address', async () => {
  const fetch = stub(async () => json(happy))
  expect(await predict("I'm happy")).toEqual(happy)
  const [url, init] = fetch.mock.calls[0]!
  expect(url).toBe('/api/predict')
  expect(init).toMatchObject({ method: 'POST', body: JSON.stringify({ text: "I'm happy" }) })
})

test.each([
  ['network failure', async () => { throw new TypeError('Failed to fetch') }, 'offline'],
  ['proxy error without JSON', async () => new Response('', { status: 500 }), 'offline'],
  ['HTML instead of the API', async () => new Response('<!doctype html>', { status: 200 }), 'offline'],
  ['model not loaded', async () => json({ error: { code: 'model_unavailable', message: 'x' } }, 503), 'model_unavailable'],
  ['invalid input', async () => json({ error: { code: 'invalid_input', message: 'text: must not be blank' } }, 422), 'invalid_input'],
  ['internal error', async () => json({ error: { code: 'internal_error', message: 'x' } }, 500), 'unexpected'],
])('%s', async (_name, reply, kind) => {
  stub(reply)
  await expect(predict('hi')).rejects.toMatchObject({ name: 'ApiError', kind })
})

test('health accepts 503 as a valid answer', async () => {
  const body = { status: 'unavailable', model_loaded: false, model: null, features: null }
  stub(async () => json(body, 503))
  expect(await getHealth()).toEqual(body)
})

test('counts and trims text like the backend', () => {
  expect(charCount('😭😭')).toBe(2)
  expect(charCount('नमस्ते')).toBe(6)
  expect(['', ' \n\t', '\x1c\x85'].map(isBlank)).toEqual([true, true, true])
  expect(isBlank(' a ')).toBe(false)
  expect([formatScore(-1.149), formatScore(-0.001), formatScore(1.5)]).toEqual(['−1.15', '0.00', '1.50'])
})

test.each([
  ['seconds', '24', 24],
  ['a date', new Date(Date.now() + 30_000).toUTCString(), 30],
  ['a date in the past', new Date(0).toUTCString(), 0],
  ['no header', null, 60],
  ['an unusable header', 'soon', 60],
])('too many requests: Retry-After with %s', async (_name, header, seconds) => {
  stub(async () => new Response('<html>busy</html>', { status: 429, headers: header === null ? {} : { 'Retry-After': header } }))
  const error = await predict('hi').catch((e: unknown) => e as { kind: string; retryAfter: number })
  expect(error).toMatchObject({ name: 'ApiError', kind: 'rate_limited' })
  expect(Math.abs((error as { retryAfter: number }).retryAfter - seconds)).toBeLessThanOrEqual(1)
})

test('durations read naturally', () => {
  expect([1, 24, 90, 91, 3600].map(duration)).toEqual(['1 second', '24 seconds', '90 seconds', '2 minutes', '60 minutes'])
})
