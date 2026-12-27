import { act, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { happy, healthy, json } from './fixtures'

vi.mock('../src/api/history', () => import('./noHistory'))

type Reply = (url: string, init: RequestInit) => Response | Promise<Response>
const loadingPage = () => new Response('<!doctype html><title>Loading</title>', { status: 503 })
const refused = () => { throw new TypeError('Failed to fetch') } // what a browser reports when CORS headers are missing
/** A request that is held until the signal ends it, as fetch does. */
const held: Reply = (_url, init) => new Promise((_, reject) => init.signal!.addEventListener('abort', () => reject(init.signal!.reason)))

function setUp(apiUrl: string, reply: Reply) {
  vi.stubEnv('VITE_API_URL', apiUrl)
  const fetch = vi.fn(async (url: string, init?: RequestInit) => reply(url, init!))
  vi.stubGlobal('fetch', fetch)
  return fetch
}
const HOSTED = 'https://api.example'
const seconds = (n: number) => act(() => vi.advanceTimersByTimeAsync(n * 1000))

beforeEach(() => {
  vi.resetModules()
  vi.useFakeTimers()
  // The real one does not follow the fake clock.
  vi.spyOn(AbortSignal, 'timeout').mockImplementation((ms) => {
    const c = new AbortController()
    setTimeout(() => c.abort(new DOMException('', 'TimeoutError')), ms)
    return c.signal
  })
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
})

describe('requests to a hosted backend', () => {
  test.each([['its host shows a loading page', loadingPage], ['its host refuses requests', refused]])('are repeated while %s', async (_name, asleep) => {
    let calls = 0
    const fetch = setUp(HOSTED, () => (++calls < 4 ? asleep() : json(happy)))
    const { predict } = await import('../src/api/client')
    const result = predict('hi')
    await vi.advanceTimersByTimeAsync(14_000)
    expect(fetch).toHaveBeenCalledTimes(3)
    await vi.advanceTimersByTimeAsync(1_000)
    expect(await result).toEqual(happy)
  })

  test.each([['refused', refused], ['held', held]])('end after two minutes when they are %s', async (_name, reply) => {
    const fetch = setUp(HOSTED, reply)
    const { predict } = await import('../src/api/client')
    let error: unknown
    predict('hi').catch((e: unknown) => { error = e })
    await vi.advanceTimersByTimeAsync(119_000)
    expect(error).toBeUndefined()
    await vi.advanceTimersByTimeAsync(2_000)
    expect(error).toMatchObject({ kind: 'offline' })
    const calls = fetch.mock.calls.length
    await vi.advanceTimersByTimeAsync(60_000)
    expect(fetch).toHaveBeenCalledTimes(calls)
  })

  test('stop at once when they are cancelled between two tries', async () => {
    const fetch = setUp(HOSTED, refused)
    const { predict } = await import('../src/api/client')
    const controller = new AbortController()
    let error: unknown
    predict('hi', controller.signal).catch((e: unknown) => { error = e })
    await vi.advanceTimersByTimeAsync(2_000)
    controller.abort('cancelled')
    await vi.advanceTimersByTimeAsync(30_000)
    expect(error).toBe('cancelled')
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  test.each([
    ['a real answer', () => json({ error: { code: 'internal_error', message: 'x' } }, 500), 'unexpected'],
    ['a missing model', () => json({ error: { code: 'model_unavailable', message: 'x' } }, 503), 'model_unavailable'],
  ])('are not repeated after %s', async (_name, reply, kind) => {
    const fetch = setUp(HOSTED, reply)
    const { predict } = await import('../src/api/client')
    await expect(predict('hi')).rejects.toMatchObject({ kind })
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  test('are not repeated without an internet connection', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    const fetch = setUp(HOSTED, refused)
    const { predict } = await import('../src/api/client')
    await expect(predict('hi')).rejects.toMatchObject({ kind: 'offline' })
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})

test('on your own computer, a missing backend is reported at once', async () => {
  const fetch = setUp('', refused)
  const { predict } = await import('../src/api/client')
  await expect(predict('hi')).rejects.toMatchObject({ kind: 'offline' })
  expect(fetch).toHaveBeenCalledTimes(1)
})

describe('the page', () => {
  const open = async () => {
    const { App } = await import('./signedIn')
    render(<MemoryRouter initialEntries={['/analyze']}><App /></MemoryRouter>)
  }
  const notice = () => screen.queryByText('The backend is waking up')

  test('says that the backend is waking up, and stops when it is ready', async () => {
    let ready = false
    setUp(HOSTED, () => (ready ? json(healthy) : loadingPage()))
    await open()
    await seconds(3)
    expect(notice()).toBeNull()
    await seconds(2)
    expect(notice()).toBeVisible()
    expect(screen.getByText('Backend waking up…')).toBeInTheDocument()
    ready = true
    await seconds(5)
    expect(notice()).toBeNull()
    expect(screen.getByText('Model ready')).toBeInTheDocument()
  })

  test('says offline after two minutes, and does not claim to be waking up again', async () => {
    setUp(HOSTED, refused)
    await open()
    await seconds(121)
    expect(screen.getByText('Backend offline')).toBeInTheDocument()
    await seconds(60)
    expect(notice()).toBeNull()
    expect(screen.getByText('Backend offline')).toBeInTheDocument()
  })

  test('shows nothing for a fast backend, and checks it every 30 seconds', async () => {
    const fetch = setUp(HOSTED, () => json(healthy))
    await open()
    await seconds(65)
    expect(notice()).toBeNull()
    expect(fetch).toHaveBeenCalledTimes(3)
  })

  test('never mentions waking up on your own computer', async () => {
    setUp('', held)
    await open()
    await seconds(10)
    expect(notice()).toBeNull()
    await seconds(6)
    expect(screen.getByText('Backend offline')).toBeInTheDocument()
  })
})

describe('on Render, where the website and the backend share one address', () => {
  test('requests stay on that address, and a sleeping backend is waited for', async () => {
    vi.stubEnv('MODE', 'hosted')
    let calls = 0
    const fetch = setUp('', () => (++calls < 3 ? loadingPage() : json(happy)))
    const { predict } = await import('../src/api/client')
    const result = predict('hi')
    await vi.advanceTimersByTimeAsync(10_000)
    expect(await result).toEqual(happy)
    expect(new Set(fetch.mock.calls.map(([url]) => url))).toEqual(new Set(['/api/predict']))
  })

  test('the page says that messages go to a server, and never how to start one', async () => {
    vi.stubEnv('MODE', 'hosted')
    setUp('', refused)
    const { App } = await import('./signedIn')
    render(<MemoryRouter initialEntries={['/analyze']}><App /></MemoryRouter>)
    expect(screen.getByText(/sent to an online server/)).toBeVisible()
    await seconds(5)
    expect(screen.getByText('The backend is waking up')).toBeVisible()
    expect(document.body).not.toHaveTextContent('uvicorn')
  })
})
