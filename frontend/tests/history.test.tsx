import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { App } from './signedIn'
import type { Prediction } from '../src/api/types'
import { countEmotions, type SavedHistory } from '../src/lib/history'
import { sampleHistory } from '../src/lib/sampleHistory'
import { SAMPLE_CSV } from '../src/lib/sampleBatch'
import { allTime, lastDays } from '../src/lib/period'
import { activity, emotionMix, totals } from '../src/lib/summary'
import { close, happy, healthy, json, negated } from './fixtures'
import { historyServer, message, savedFile } from './historyServer'

let server = historyServer()
const put = (data: Partial<SavedHistory>) => { server = historyServer(data) }
const bigFile = () => savedFile({ emotions: { ...countEmotions([]), fear: { count: 1000, sure: 900 } } })
const down = () => { throw new TypeError('Failed to fetch') }
const OLD = 'emotis.history'
const oldMessage = { ...message(1), text: 'from the browser' }
const putOld = (data: object) => localStorage.setItem(OLD, JSON.stringify({ saving: true, messages: [], files: [], ...data }))
beforeEach(() => put({}))

async function open(path: string, reply: (text: string) => Prediction = () => happy) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/health') return json(healthy)
    const history = await server.answer(url, init)
    if (history) return history
    const body = JSON.parse(init!.body as string)
    if (url === '/api/predict') server.remember(body.text, reply(body.text))
    if (url === '/api/predict') return json(reply(body.text))
    return json({ count: body.texts.length, results: body.texts.map((t: string, index: number) => ({ ...reply(t), index })) })
  }))
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
  await waitFor(() => expect(server.sent).not.toEqual([]))
  await waitFor(() => expect(screen.queryByText('Loading your history')).toBeNull())
  return { user: userEvent.setup() }
}
async function go(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.click(within(screen.getByRole('navigation')).getByRole('link', { name }))
  // The heading gets focus a moment later. Typing before that would lose letters.
  await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveFocus())
}
const fact = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling!.textContent
async function analyze(user: ReturnType<typeof userEvent.setup>, text: string) {
  await user.clear(screen.getByLabelText('Message'))
  await user.type(screen.getByLabelText('Message'), text)
  await user.click(screen.getByRole('button', { name: 'Analyze' }))
  await waitFor(() => expect(document.querySelector('blockquote')).toHaveTextContent(text))
}
afterEach(() => vi.restoreAllMocks())

describe('saving', () => {
  test('an analyzed message appears in History, newest first, with its trust', async () => {
    const { user } = await open('/analyze', (t) => (t === 'second' ? negated : happy))
    await analyze(user, 'first')
    await analyze(user, 'second')
    await user.click(await screen.findByRole('link', { name: 'Saved in History' }))
    const rows = within(screen.getByRole('table')).getAllByRole('row').slice(1).map((r) => r.textContent)
    expect(rows).toEqual([expect.stringMatching(/second.*JoyMay be reversed1\.57/), expect.stringMatching(/first.*JoyConfident1\.57/)])
    expect(localStorage).toHaveLength(0)
  })

  test('the Analyzer says that messages are saved before anything is sent, and when they are not', async () => {
    const { user } = await open('/analyze')
    expect(screen.getByText(/are saved in your account/)).toBeVisible()
    await go(user, 'History')
    await user.click(screen.getByLabelText('Save new results'))
    expect(await screen.findByText(/Saving is off/)).toBeVisible()
    expect(server.sent.find((r) => r.method === 'PATCH')!.body).toEqual({ save_history: false })
    await go(user, 'Analyzer')
    expect(screen.getByText(/Saving is off/)).toBeVisible()
    await analyze(user, 'private')
    await waitFor(() => expect(server.sent.at(-1)!.method).toBe('GET'))
    expect(screen.queryByText('Saved in History')).toBeNull()
  })

  test('does not claim a message was saved when the history cannot confirm it', async () => {
    const { user } = await open('/analyze')
    server.override['GET /api/history'] = down
    await analyze(user, 'hello')
    expect(screen.queryByText('Saved in History')).toBeNull()
  })

  test('a file sends its name and totals to the history but none of its messages', async () => {
    const { user } = await open('/batch', (t) => (t === 'secret two' ? close : happy))
    await user.upload(screen.getByLabelText('CSV file'), new File(['text\nsecret one\nsecret two\n" "\n'], 'mine.csv'))
    await user.click(await screen.findByRole('button', { name: 'Analyze 2 messages' }))
    await waitFor(() => expect(server.files).toHaveLength(1))
    expect(JSON.stringify(server.sent)).not.toContain('secret')
    expect(server.files[0]).toMatchObject({ name: 'mine.csv', emotions: { joy: { count: 2, sure: 1 } } })
    await go(user, 'History')
    expect(await screen.findByText(/2 analyzed, 1 unsure/)).toBeVisible()
  })

  test('says when a finished file could not be saved, and can save it again', async () => {
    const { user } = await open('/batch')
    server.override['POST /api/history/files'] = down
    await user.upload(screen.getByLabelText('CSV file'), new File(['text\nhello'], 'mine.csv'))
    await user.click(await screen.findByRole('button', { name: 'Analyze 1 message' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('This file is not in your history')
    expect(screen.getByRole('heading', { name: 'Results' })).toBeVisible()
    server.override = {}
    await user.click(screen.getByRole('button', { name: 'Save again' }))
    await waitFor(() => expect(server.files).toHaveLength(1))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  test('the built-in sample file stays out of the history', async () => {
    const { user } = await open('/batch')
    await user.click(screen.getByRole('button', { name: 'Try sample messages' }))
    await user.click(await screen.findByRole('button', { name: /^Analyze 11/ }))
    await screen.findByRole('heading', { name: 'Results' })
    expect(SAMPLE_CSV).toContain('flat')
    expect(server.sent.every((r) => r.method === 'GET')).toBe(true)
  })
})

describe('managing', () => {
  test('removes one entry, and clears everything only after confirmation', async () => {
    put({ messages: [message(1), message(2)], files: [savedFile()] })
    const { user } = await open('/history')
    await user.click(screen.getByRole('button', { name: 'Remove: message 1' }))
    await waitFor(() => expect(screen.queryByText('message 1')).toBeNull())
    expect(server.messages.map((m) => m.id)).toEqual(['m2'])
    await user.click(screen.getByRole('button', { name: 'Clear history' }))
    expect(screen.getByRole('button', { name: 'Keep' })).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Keep' }))
    expect(server.files).toHaveLength(1)
    await user.click(screen.getByRole('button', { name: 'Clear history' }))
    await user.click(screen.getByRole('button', { name: 'Delete all' }))
    expect(await screen.findByText('Nothing saved yet')).toBeVisible()
    expect(server.sent.map((r) => `${r.method} ${r.path}`).filter((r) => !r.startsWith('GET'))).toEqual(['DELETE /api/history/messages/m1', 'DELETE /api/history'])
  })

  test('a change that failed is not shown as made', async () => {
    put({ messages: [message(1)], files: [savedFile()] })
    const { user } = await open('/history')
    Object.assign(server.override, { 'DELETE /api/history/messages/m1': down, 'PATCH /api/auth/me': down, 'DELETE /api/history': down })
    await user.click(screen.getByRole('button', { name: 'Remove: message 1' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The change was not made')
    expect(screen.getByText('message 1')).toBeVisible()
    await user.click(screen.getByLabelText('Save new results'))
    expect(await screen.findByRole('alert')).toBeVisible()
    expect(screen.getByLabelText('Save new results')).toBeChecked()
    await user.click(screen.getByRole('button', { name: 'Clear history' }))
    await user.click(screen.getByRole('button', { name: 'Delete all' }))
    expect(await screen.findByRole('button', { name: 'Clear history' })).toBeVisible()
    expect(screen.getByText('message 1')).toBeVisible()
  })

  test('an entry that another tab already removed just disappears', async () => {
    put({ messages: [message(1)] })
    const { user } = await open('/history')
    server.messages = []
    server.override['DELETE /api/history/messages/m1'] = () => json({ error: { code: 'not_found', message: 'x' } }, 404)
    await user.click(screen.getByRole('button', { name: 'Remove: message 1' }))
    expect(await screen.findByText('Nothing saved yet')).toBeVisible()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  test('coming back to the window shows what changed elsewhere', async () => {
    await open('/history')
    server.messages = [message(1)]
    window.dispatchEvent(new Event('focus'))
    expect(await screen.findByText('message 1')).toBeVisible()
  })

  test.each([['/history', 'Nothing saved yet'], ['/dashboard', 'Sample data']])('%s does not look empty while it loads or when that fails', async (path, empty) => {
    let fail: (e: Error) => void = () => {}
    put({ messages: [message(1)] })
    server.override['GET /api/history'] = () => new Promise((_, reject) => { fail = reject })
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => (await server.answer(url, init)) ?? json(healthy)))
    render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
    expect(screen.getByText('Loading your history')).toBeVisible()
    expect(screen.queryByText(empty)).toBeNull()
    await waitFor(() => expect(server.sent).toHaveLength(1))
    fail(new TypeError('Failed to fetch'))
    expect(await screen.findByRole('alert')).toHaveTextContent('Your history is kept there')
    expect(screen.queryByText(empty)).toBeNull()
    server.override = {}
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('message 1')).toBeVisible()
  })

  test('an answer of the wrong shape is refused', async () => {
    server.override['GET /api/history'] = () => json({ saving: true, messages: [{ ...message(1), created_at: 'soon' }], files: [] })
    await open('/history')
    expect(await screen.findByRole('alert')).toHaveTextContent('The backend’s answer wasn’t understood')
  })

  test('keeps the last known history when an update fails, and says so', async () => {
    put({ messages: [message(1)] })
    await open('/history')
    server.override['GET /api/history'] = down
    window.dispatchEvent(new Event('focus'))
    expect(await screen.findByRole('alert')).toHaveTextContent('may be out of date')
    expect(screen.getByText('message 1')).toBeVisible()
  })
})

describe('results from before there were accounts', () => {
  const card = () => screen.queryByRole('heading', { name: 'Older results in this browser' })

  test('are never sent or shown without a click, and stay in the browser after being added', async () => {
    putOld({ messages: [oldMessage], files: [savedFile({ name: 'old.csv' })] })
    const before = localStorage.getItem(OLD)
    const { user } = await open('/dashboard')
    expect(screen.getByText('Sample data')).toBeVisible()
    await user.click(screen.getByRole('link', { name: 'Add them in History' }))
    expect(card()).toBeVisible()
    expect(screen.getByText(/1 message and 1 file are still here/)).toBeVisible()
    expect(document.body).not.toHaveTextContent('from the browser')
    expect(server.sent.every((r) => r.method === 'GET')).toBe(true)
    await user.click(screen.getByRole('button', { name: 'Add to my account' }))
    expect(await screen.findByText(/Added to your account: 1 message and 1 file/)).toBeVisible()
    expect(await screen.findByText('from the browser')).toBeVisible()
    const { emotions } = savedFile()
    expect(server.sent.find((r) => r.method === 'POST')!.body).toEqual({
      messages: [{ text: 'from the browser', created_at: new Date(oldMessage.at).toISOString() }],
      files: [{ name: 'old.csv', skipped: 1, emotions, created_at: expect.any(String) }] })
    expect(localStorage.getItem(OLD)).toBe(before)
  })

  test('can be deleted from the browser, after confirmation', async () => {
    putOld({ messages: [oldMessage] })
    const { user } = await open('/history')
    await user.click(screen.getByRole('button', { name: 'Delete from this browser' }))
    await user.click(screen.getByRole('button', { name: 'Keep' }))
    expect(localStorage.getItem(OLD)).not.toBeNull()
    await user.click(screen.getByRole('button', { name: 'Delete from this browser' }))
    await user.click(screen.getByRole('button', { name: 'Delete' }))
    expect(card()).toBeNull()
    expect(localStorage).toHaveLength(0)
    expect(document.body).not.toHaveFocus()
    expect(server.sent.every((r) => r.method === 'GET')).toBe(true)
  })

  test('that are already in the account are not added twice', async () => {
    put({ messages: [oldMessage] })
    putOld({ messages: [oldMessage] })
    const { user } = await open('/history')
    await user.click(screen.getByRole('button', { name: 'Add to my account' }))
    expect(await screen.findByText(/Nothing was added/)).toBeVisible()
  })

  test('a failed import keeps everything and can be tried again', async () => {
    putOld({ messages: [oldMessage] })
    server.override['POST /api/history/import'] = down
    const { user } = await open('/history')
    await user.click(screen.getByRole('button', { name: 'Add to my account' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The backend did not respond')
    expect(localStorage.getItem(OLD)).not.toBeNull()
    server.override = {}
    await user.click(screen.getByRole('button', { name: 'Add to my account' }))
    expect(await screen.findByText(/Added to your account: 1 message\./)).toBeVisible()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  test.each([['nothing', null], ['not JSON', '{oops'], ['the wrong shape', '[1]'], ['only the old switch', '{"saving":false,"messages":[],"files":[]}']])(
    'nothing is offered when the browser holds %s', async (_name, raw) => {
      if (raw !== null) localStorage.setItem(OLD, raw)
      await open('/history')
      expect(card()).toBeNull()
      expect(screen.getByText('Nothing saved yet')).toBeVisible()
    })

  test('damaged entries are left out, because one would make the backend refuse them all', async () => {
    putOld({
      messages: [oldMessage, { ...oldMessage, text: ' ' }, { ...oldMessage, text: 'x'.repeat(2001) }, { ...oldMessage, at: 1e300 }, null],
      files: [savedFile({ emotions: {} as never }), savedFile({ name: '' }), savedFile({ skipped: 2_000_000 }), savedFile({ emotions: { ...countEmotions([]), joy: { count: 1, sure: 5 } } })] })
    const { user } = await open('/history')
    await user.click(screen.getByRole('button', { name: 'Add to my account' }))
    await waitFor(() => expect(server.sent.find((r) => r.method === 'POST')?.body).toEqual({ messages: [{ text: 'from the browser', created_at: expect.any(String) }], files: [] }))
  })
})

describe('dashboard', () => {
  test('shows labelled sample data until something real is saved', async () => {
    const { user } = await open('/dashboard')
    expect(screen.getByText('Sample data')).toBeVisible()
    await go(user, 'Analyzer')
    await analyze(user, 'my real one')
    await go(user, 'Dashboard')
    await waitFor(() => expect(screen.queryByText('Sample data')).toBeNull())
    expect(screen.queryByText(/furious/)).toBeNull()
    expect(fact('Messages analyzed')).toBe('1')
    expect(screen.getByText('my real one')).toBeVisible()
  })

  test('adds up messages and files, and can show either alone', async () => {
    put({ messages: [message(1), message(2, { emotion: 'fear', trust: 'uncertain' })], files: [bigFile()] })
    const { user } = await open('/dashboard')
    const all = () => ['Messages analyzed', 'Confident', 'Need a second look'].map(fact)
    expect(all()).toEqual(['1,002', '901', '101'])
    expect(screen.getByRole('row', { name: /^Fear/ })).toHaveTextContent('1,001 99.9%101 unsure')
    await user.click(screen.getByRole('button', { name: 'Single messages' }))
    expect(all()).toEqual(['2', '1', '1'])
    await user.click(screen.getByRole('button', { name: 'Batch files' }))
    expect(all()).toEqual(['1,000', '900', '100'])
    expect(screen.queryByRole('heading', { name: 'Latest messages' })).toBeNull()
  })

  test('says so when there is nothing of the chosen kind', async () => {
    put({ messages: [message(1)] })
    const { user } = await open('/dashboard')
    await user.click(screen.getByRole('button', { name: 'Batch files' }))
    expect(screen.getByText('No files in your history yet.')).toBeVisible()
  })

  test('days use local dates and leave out older results', () => {
    const now = new Date(2026, 2, 31, 0, 5)
    const at = (...d: [number, number, number, number, number]) => new Date(...d).getTime()
    const history = { saving: true, files: [], messages: [
      message(1, { at: at(2026, 2, 31, 0, 1) }), message(2, { at: at(2026, 2, 30, 23, 59), trust: 'negated' }),
      message(3, { at: at(2026, 2, 18, 0, 0) }), message(4, { at: at(2026, 2, 17, 23, 59) })] }
    const { unit, buckets: days } = activity(history, 'all', lastDays(14, now))
    expect(unit).toBe('day')
    expect(days).toHaveLength(14)
    expect(new Set(days.map((d) => d.date.toDateString())).size).toBe(14)
    expect(days.map((d) => [d.sure, d.unsure]).filter(([a, b]) => a! + b! > 0)).toEqual([[1, 0], [0, 1], [1, 0]])
  })

  test('sample totals are consistent', () => {
    const early = new Date(2026, 0, 5, 0, 30)
    expect(Math.max(...sampleHistory(early).messages.map((m) => m.at))).toBeLessThanOrEqual(early.getTime())
    const sample = sampleHistory()
    const { count, sure } = totals(emotionMix(sample, 'all'))
    expect(sure).toBeLessThan(count)
    expect(activity(sample, 'all', allTime(sample)).buckets.reduce((n, d) => n + d.sure + d.unsure, 0)).toBe(count)
    for (const f of sample.files) for (const c of Object.values(f.emotions)) expect(c.sure).toBeLessThanOrEqual(c.count)
  })
})
