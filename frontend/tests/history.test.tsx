import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, test, vi } from 'vitest'
import { App } from '../src/App'
import type { Prediction } from '../src/api/types'
import { countEmotions, type SavedFile, type SavedMessage } from '../src/lib/history'
import { sampleHistory } from '../src/lib/sampleHistory'
import { SAMPLE_CSV } from '../src/lib/sampleBatch'
import { allTime, lastDays } from '../src/lib/period'
import { activity, emotionMix, totals } from '../src/lib/summary'
import { close, happy, healthy, json, negated } from './fixtures'

const KEY = 'emotis.history'
const stored = () => JSON.parse(localStorage.getItem(KEY) ?? 'null')
const message = (i: number, extra: Partial<SavedMessage> = {}): SavedMessage =>
  ({ id: `m${i}`, at: Date.now() - i * 1000, text: `message ${i}`, emotion: 'joy', trust: 'confident', margin: 1.5, ...extra })
const savedFile = (extra: Partial<SavedFile> = {}): SavedFile => ({
  id: 'f1', at: Date.now(), name: 'week.csv', skipped: 1,
  emotions: { ...countEmotions([]), fear: { count: 1000, sure: 900 } }, ...extra })
const put = (data: object) => localStorage.setItem(KEY, JSON.stringify({ saving: true, messages: [], files: [], ...data }))

function open(path: string, reply: (text: string) => Prediction = () => happy) {
  const sent: string[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/health') return json(healthy)
    const body = JSON.parse(init!.body as string)
    sent.push(url)
    if (url === '/api/predict') return json(reply(body.text))
    if (url === '/api/batch-predict') return json({ count: body.texts.length, results: body.texts.map((t: string, index: number) => ({ ...reply(t), index })) })
    return new Response('', { status: 500 })
  }))
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
  return { user: userEvent.setup(), sent }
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
    const { user } = open('/analyze', (t) => (t === 'second' ? negated : happy))
    await analyze(user, 'first')
    await analyze(user, 'second')
    await user.click(screen.getByRole('link', { name: 'Saved in History' }))
    const rows = within(screen.getByRole('table')).getAllByRole('row').slice(1).map((r) => r.textContent)
    expect(rows).toEqual([expect.stringMatching(/second.*JoyMay be reversed1\.57/), expect.stringMatching(/first.*JoyConfident1\.57/)])
  })

  test('nothing is saved while saving is off, and the page does not claim it was', async () => {
    const { user } = open('/history')
    await user.click(screen.getByLabelText('Save new results'))
    expect(screen.getByText(/Saving is off/)).toBeVisible()
    await go(user, 'Analyzer')
    await analyze(user, 'private')
    expect(screen.queryByText('Saved in History')).toBeNull()
    expect(localStorage.getItem(KEY)).not.toContain('private')
    expect(stored()).toEqual({ saving: false, messages: [], files: [] })
  })

  test('a failed analysis is not saved', async () => {
    const { user } = open('/analyze')
    vi.stubGlobal('fetch', vi.fn(async () => new Response('', { status: 500 })))
    await user.type(screen.getByLabelText('Message'), 'hello')
    await user.click(screen.getByRole('button', { name: 'Analyze' }))
    await screen.findByRole('alert')
    expect(stored()).toBeNull()
  })

  test('keeps only the latest 200 messages', async () => {
    put({ messages: Array.from({ length: 200 }, (_, i) => message(i)) })
    const { user } = open('/analyze')
    await analyze(user, 'newest')
    const { messages } = stored()
    expect([messages.length, messages[0].text, messages.at(-1).text]).toEqual([200, 'newest', 'message 198'])
  })

  test('a file saves its name and totals but none of its messages', async () => {
    const { user } = open('/batch', (t) => (t === 'secret two' ? close : happy))
    await user.upload(screen.getByLabelText('CSV file'), new File(['text\nsecret one\nsecret two\n" "\n'], 'mine.csv'))
    await user.click(await screen.findByRole('button', { name: 'Analyze 2 messages' }))
    await waitFor(() => expect(stored()?.files).toHaveLength(1))
    expect(localStorage.getItem(KEY)).not.toContain('secret')
    expect(stored().files[0]).toMatchObject({ name: 'mine.csv', emotions: { joy: { count: 2, sure: 1 } } })
    await go(user, 'History')
    expect(screen.getByText(/2 analyzed, 1 unsure/)).toBeVisible()
  })

  test('the built-in sample file stays out of the history', async () => {
    const { user } = open('/batch')
    await user.click(screen.getByRole('button', { name: 'Try sample messages' }))
    await user.click(await screen.findByRole('button', { name: /^Analyze 11/ }))
    await screen.findByRole('heading', { name: 'Results' })
    expect(SAMPLE_CSV).toContain('flat')
    expect(stored()).toBeNull()
  })
})

describe('managing', () => {
  test('removes one entry, and clears everything only after confirmation', async () => {
    put({ messages: [message(1), message(2)], files: [savedFile()] })
    const { user } = open('/history')
    await user.click(screen.getByRole('button', { name: 'Remove: message 1' }))
    expect(stored().messages.map((m: SavedMessage) => m.id)).toEqual(['m2'])
    await user.click(screen.getByRole('button', { name: 'Clear history' }))
    expect(screen.getByRole('button', { name: 'Keep' })).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Keep' }))
    expect(stored().files).toHaveLength(1)
    await user.click(screen.getByRole('button', { name: 'Clear history' }))
    await user.click(screen.getByRole('button', { name: 'Delete all' }))
    expect(stored()).toEqual({ saving: true, messages: [], files: [] })
    expect(screen.getByText('Nothing saved yet')).toBeVisible()
  })

  test.each([['not JSON', '{oops'], ['the wrong shape', '[1]'], ['null', 'null']])('survives stored data that is %s', (_name, raw) => {
    localStorage.setItem(KEY, raw)
    open('/history')
    expect(screen.getByText('Nothing saved yet')).toBeVisible()
  })

  test('leaves out damaged entries and keeps good ones', () => {
    put({
      messages: [message(1), message(2, { emotion: 'bored' as never }), message(3, { trust: 'toString' as never }), null, message(4, { at: 1e300 })],
      files: [savedFile({ emotions: {} as never }), savedFile({ emotions: { ...countEmotions([]), joy: { count: 1, sure: 5 } } })] })
    open('/history')
    expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(2)
    expect(screen.queryByRole('heading', { name: 'Files' })).toBeNull()
  })

  test('says so when the browser refuses to store', async () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new DOMException('full', 'QuotaExceededError') })
    const { user } = open('/analyze')
    await analyze(user, 'hello')
    expect(screen.queryByText('Saved in History')).toBeNull()
    await go(user, 'History')
    expect(screen.getByRole('alert')).toHaveTextContent('could not store')
    expect(screen.getByText('hello')).toBeVisible()
    vi.restoreAllMocks()
    await user.click(screen.getByRole('button', { name: 'Remove: hello' }))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  test('follows changes made in another tab', async () => {
    open('/history')
    put({ messages: [message(1)] })
    window.dispatchEvent(new StorageEvent('storage', { key: KEY }))
    expect(await screen.findByText('message 1')).toBeVisible()
  })
})

describe('dashboard', () => {
  test('shows labelled sample data until something real is saved', async () => {
    const { user } = open('/dashboard')
    expect(screen.getByText('Sample data')).toBeVisible()
    expect(stored()).toBeNull()
    await go(user, 'Analyzer')
    await analyze(user, 'my real one')
    await go(user, 'Dashboard')
    expect(screen.queryByText('Sample data')).toBeNull()
    expect(screen.queryByText(/furious/)).toBeNull()
    expect(fact('Messages analyzed')).toBe('1')
    expect(screen.getByText('my real one')).toBeVisible()
  })

  test('adds up messages and files, and can show either alone', async () => {
    put({ messages: [message(1), message(2, { emotion: 'fear', trust: 'uncertain' })], files: [savedFile()] })
    const { user } = open('/dashboard')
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
    const { user } = open('/dashboard')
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
