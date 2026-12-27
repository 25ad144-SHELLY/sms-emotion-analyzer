import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import { App } from './signedIn'
import type { Prediction } from '../src/api/types'
import type { SavedHistory } from '../src/lib/history'
import { allTime, customRange, lastDays, steps, toField, unitFor, within as inRange } from '../src/lib/period'
import { buildReport } from '../src/lib/report'
import { activity } from '../src/lib/summary'
import { formatShare, formatTime, searchable } from '../src/lib/text'
import { close, happy, healthy, json, negated } from './fixtures'
import { historyServer, message, savedFile as file } from './historyServer'

const DAY = 86_400_000
let server = historyServer()
const put = (data: Partial<SavedHistory>) => { server = historyServer(data) }
beforeEach(() => put({}))

async function open(path: string, reply: (text: string) => Prediction = () => happy) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/health') return json(healthy)
    const history = await server.answer(url, init)
    if (history) return history
    const { text, texts } = JSON.parse(init!.body as string)
    if (texts) return json({ count: texts.length, results: texts.map((t: string, index: number) => ({ ...reply(t), index })) })
    server.remember(text, reply(text))
    return json(reply(text))
  }))
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
  await waitFor(() => expect(server.sent).not.toEqual([]))
  await waitFor(() => expect(screen.queryByText('Loading your history')).toBeNull())
  return userEvent.setup()
}
type User = ReturnType<typeof userEvent.setup>
const rows = () => within(screen.getByRole('table', { name: 'Results for each message' })).getAllByRole('row').slice(1).map((r) => r.querySelector('p')!.textContent)
const fact = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling!.textContent
const button = (name: string | RegExp) => screen.getByRole('button', { name })
async function analyze(user: User, text: string) {
  await user.clear(screen.getByLabelText('Message'))
  await user.type(screen.getByLabelText('Message'), text)
  await user.click(button('Analyze'))
  await waitFor(() => expect(document.querySelector('blockquote')).toHaveTextContent(text.trim()))
}
async function runFile(user: User, content: string, name = 'mine.csv') {
  await user.upload(screen.getByLabelText('CSV file'), new File([content], name))
  await user.click(await screen.findByRole('button', { name: /^Analyze \d/ }))
  await screen.findByRole('heading', { name: 'Results' })
  await waitFor(() => expect(screen.queryByRole('progressbar')).toBeNull())
}
const parsed = (html: string) => new DOMParser().parseFromString(html, 'text/html')
const cells = (doc: Document, caption: string) =>
  [...[...doc.querySelectorAll('h2')].find((h) => h.textContent === caption)!.nextElementSibling!.querySelectorAll('tbody tr')]
    .map((r) => [...r.children].map((c) => c.textContent))
afterEach(() => vi.restoreAllMocks())

describe('text helpers', () => {
  test('shares never round a real part away or up to everything', () => {
    expect([[0, 0], [0, 5], [5, 5], [1, 3], [1, 5000], [4999, 5000], [1, 1000]].map(([a, b]) => formatShare(a!, b!)))
      .toEqual(['0%', '0%', '100%', '33.3%', '<0.1%', '>99.9%', '0.1%'])
  })
  test('search text ignores case and curly apostrophes', () => expect(searchable('I\u2019M Here')).toBe("i'm here"))
  test('times show the year only for other years', () => {
    expect(formatTime(new Date(2020, 0, 2, 3, 4).getTime())).toContain('2020')
    expect(formatTime(Date.now())).not.toContain(String(new Date().getFullYear()))
  })
})

describe('batch', () => {
  const pick = (t: string) => (t.startsWith('close') ? close : t.startsWith('not') ? negated : happy)
  const CSV = 'text\nfine 1\nclose 1\nnot 1\nfine 2\n" "\n'

  test('each status has its own filter, and they can be combined', async () => {
    const user = await open('/batch', pick)
    await runFile(user, CSV)
    const all = ['fine 1', 'close 1', 'not 1', 'fine 2']
    const pressed = () => within(screen.getByRole('group', { name: 'Status' })).getAllByRole('button', { pressed: true }).map((b) => b.textContent)
    expect([rows(), pressed()]).toEqual([all, ['All']])
    await user.click(button('Confident 2'))
    expect(rows()).toEqual(['fine 1', 'fine 2'])
    await user.click(button('Confident 2'))
    await user.click(button('Uncertain 1'))
    expect(rows()).toEqual(['close 1'])
    expect(screen.getByText('1 of 4 messages')).toBeVisible()
    await user.click(button('May be reversed 1'))
    expect([rows(), pressed()]).toEqual([['close 1', 'not 1'], ['Uncertain 1', 'May be reversed 1']])
    await user.click(button('Confident 2'))
    expect([rows(), pressed()]).toEqual([all, ['All']])
  })

  test.each([['/batch'], ['/analyze']])('the backend status on %s recovers as soon as an answer arrives', async (path) => {
    const user = await open(path)
    const working = globalThis.fetch
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('no connection') }))
    if (path === '/batch') {
      await user.upload(screen.getByLabelText('CSV file'), new File([CSV], 'a.csv'))
      await user.click(await screen.findByRole('button', { name: /^Analyze \d/ }))
    } else {
      await user.type(screen.getByLabelText('Message'), 'hello')
      await user.click(button('Analyze'))
    }
    expect((await screen.findAllByText('Backend offline')).length).toBeGreaterThan(0)
    vi.stubGlobal('fetch', working)
    await user.click(button(path === '/batch' ? 'Continue' : 'Analyze'))
    await waitFor(() => expect(screen.queryByText('Backend offline')).toBeNull())
    expect(screen.getAllByText('Model ready').length).toBeGreaterThan(0)
  })

  test('filters with no matches can be cleared, and focus is kept', async () => {
    const user = await open('/batch', pick)
    await runFile(user, CSV)
    await user.selectOptions(screen.getByLabelText('Emotion'), 'Fear')
    expect(screen.getByText('No messages match these filters.')).toBeVisible()
    expect(button('Uncertain 0')).toBeVisible()
    await user.click(button('Clear filters'))
    expect(rows()).toHaveLength(4)
    expect(screen.getByLabelText('Emotion')).toHaveFocus()
  })

  test('the preview numbers rows, explains skipped ones and can grow', async () => {
    const user = await open('/batch')
    await user.upload(screen.getByLabelText('CSV file'), new File([`id,text\n${Array.from({ length: 40 }, (_, i) => `${i},${i === 1 ? '' : `line ${i}`}`).join('\n')}`], 'a.csv'))
    const list = await screen.findByRole('list', { name: 'First rows' })
    expect(within(list).getAllByRole('listitem').map((l) => l.textContent)).toEqual(
      ['Row 2line 0', 'Row 3Will be skipped: No message', 'Row 4line 2', 'Row 5line 3', 'Row 6line 4'])
    await user.click(button('Show the first 25 rows'))
    expect(within(list).getAllByRole('listitem')).toHaveLength(25)
    await user.click(button('Show fewer'))
    expect(within(list).getAllByRole('listitem')).toHaveLength(5)
  })

  test('the summary downloads as a page with totals and no message text', async () => {
    const save = vi.fn<(blob: Blob) => string>(() => 'blob:x')
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: save, revokeObjectURL: () => {} }))
    let name = ''
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { name = this.download })
    const user = await open('/batch', pick)
    await runFile(user, 'text\nfine secret\nclose secret\nnot secret\nfine secret two\n" "\n', 'week 1.csv')
    await user.click(button('Download summary'))
    const blob = save.mock.calls[0]![0]
    const html = await blob.text()
    expect([name, blob.type]).toEqual(['week 1-summary.html', 'text/html;charset=utf-8'])
    expect(html).not.toContain('secret')
    const doc = parsed(html)
    expect(cells(doc, 'Rows')).toEqual([['Rows with content', '4'], ['Analyzed', '4'], ['Skipped', '0']])
    expect(cells(doc, 'Emotions')[0]).toEqual(['Joy', '4', '100%', '2', '1', '1'])
    expect(cells(doc, 'Confidence status')).toEqual([['Confident', '2', '50%'], ['Uncertain', '1', '25%'], ['May be reversed', '1', '25%']])
  })

  const input = { name: 'a.csv', column: 'text', sample: false, rowCount: 5, predictions: [happy, close], skipped: [{ row: 3, reason: 'No message' }], at: new Date(2026, 0, 2) }
  test('the summary lists skipped rows and says when it is unfinished or a sample', () => {
    const doc = parsed(buildReport(input))
    expect(cells(doc, 'Skipped rows')).toEqual([['3', 'No message']])
    expect(cells(doc, 'Rows').at(-1)).toEqual(['Not analyzed', '2'])
    expect(doc.body.textContent).toContain('Not finished. 2 rows have no result')
    expect(doc.body.textContent).not.toContain('Sample data')
    const whole = parsed(buildReport({ ...input, rowCount: 2, skipped: [], sample: true })).body.textContent
    expect(whole).not.toContain('Not finished')
    expect(whole).toContain('Sample data')
  })
  test('file and column names cannot add code to the summary', () => {
    const doc = parsed(buildReport({ ...input, name: '<img src=x onerror=alert(1)>.csv', column: '"><script>x</script>' }))
    expect(doc.querySelector('img, script')).toBeNull()
    expect(doc.querySelector('h1')!.textContent).toBe('<img src=x onerror=alert(1)>.csv')
  })
})

describe('history', () => {
  test('search, status and sorting work together', async () => {
    put({ messages: [message(1, { text: 'I\u2019m late' }), message(2, { text: "I'M here", trust: 'uncertain' }), message(3, { text: 'other', trust: 'negated' })] })
    const user = await open('/history')
    await user.type(screen.getByLabelText('Search messages'), "i'm")
    expect(rows()).toEqual(['I\u2019m late', "I'M here"])
    expect(button('May be reversed 0')).toBeVisible()
    await user.selectOptions(screen.getByLabelText('Sort messages'), 'Oldest first')
    expect(rows()).toEqual(["I'M here", 'I\u2019m late'])
    await user.click(button('Uncertain 1'))
    expect(rows()).toEqual(["I'M here"])
    await user.click(button("Remove: I'M here"))
    expect(await screen.findByText('No messages match these filters.')).toBeVisible()
    expect(server.messages.map((m) => m.id)).toEqual(['m1', 'm3'])
    await user.click(button('Clear filters'))
    expect(rows()).toEqual(['other', 'I\u2019m late'])
  })

  test('what is searched for is not stored or sent', async () => {
    put({ messages: [message(1)] })
    const user = await open('/history')
    await user.type(screen.getByLabelText('Search messages'), 'private words')
    expect(server.sent.every((r) => r.method === 'GET')).toBe(true)
    expect([localStorage.length, sessionStorage.length]).toEqual([0, 0])
  })

  test('analyzing a message again updates its entry instead of adding one', async () => {
    put({ messages: [message(1, { text: 'other' }), message(2, { text: 'again', emotion: 'fear' })] })
    const user = await open('/analyze')
    await analyze(user, 'again')
    await analyze(user, 'again')
    await analyze(user, 'Again')
    expect(server.messages.map((m) => [m.text, m.emotion])).toEqual([['Again', 'joy'], ['again', 'joy'], ['other', 'joy']])
  })

  test('the same file is kept once, but a changed one with the same name is new', async () => {
    const user = await open('/batch', (t) => (t === 'c' ? close : happy))
    for (const content of ['text\na\nb', 'text\na\nb', 'text\na\nc']) {
      await runFile(user, content)
      await user.click(button('Change file'))
    }
    expect(server.files.map((f) => f.emotions.joy)).toEqual([{ count: 2, sure: 1 }, { count: 2, sure: 2 }])
  })

  test('files sort by date', async () => {
    put({ files: [file({ id: 'a', name: 'new.csv' }), file({ id: 'b', name: 'old.csv', at: Date.now() - DAY })] })
    const user = await open('/history')
    const names = () => screen.getAllByRole('button', { name: /^Remove/ }).map((b) => b.getAttribute('aria-label'))
    expect(names()).toEqual(['Remove: new.csv', 'Remove: old.csv'])
    await user.selectOptions(screen.getByLabelText('Sort files'), 'Oldest first')
    expect(names()).toEqual(['Remove: old.csv', 'Remove: new.csv'])
  })
})

describe('periods', () => {
  const now = new Date(2026, 2, 31, 15)
  const at = (...d: [number, number, number, number?]) => new Date(...(d as [number, number, number])).getTime()
  test('custom dates include both days, and bad ones are refused', () => {
    expect(customRange('2026-03-01', '2026-03-01')).toEqual({ from: new Date(2026, 2, 1), to: new Date(2026, 2, 2) })
    expect([customRange('2026-03-02', '2026-03-01'), customRange('', '2026-03-01'), customRange('0002-03-01', '2026-03-01')]).toEqual([null, null, null])
    expect(toField(new Date(2026, 0, 5))).toBe('2026-01-05')
  })
  test('longer periods use weeks, months and years, starting each where a calendar does', () => {
    expect([7, 30, 90, 400, 2000].map((d) => unitFor(lastDays(d, now)))).toEqual(['day', 'day', 'week', 'month', 'year'])
    const weeks = steps(lastDays(90, now), 'week').slice(1)
    expect(new Set(weeks.map((d) => d.getDay()))).toEqual(new Set([1]))
    expect(steps({ from: new Date(2025, 10, 15), to: new Date(2026, 1, 2) }, 'month').map(toField)).toEqual(['2025-11-15', '2025-12-01', '2026-01-01', '2026-02-01'])
  })
  test('the chart always adds up to what the period holds', () => {
    const history = { saving: true, files: [file({ at: at(2025, 5, 1) })], messages: [0, 6, 7, 29, 89, 200].map((d) => message(d, { at: at(2026, 2, 31 - d) })) }
    const sum = (range: { from: Date; to: Date }) => activity(history, 'all', range).buckets.reduce((s, b) => s + b.sure + b.unsure, 0)
    expect([7, 30, 90].map((d) => sum(lastDays(d, now)))).toEqual([2, 4, 5])
    expect([7, 30, 90].map((d) => inRange(history, lastDays(d, now)).messages.length)).toEqual([2, 4, 5])
    expect(sum(allTime(history, now))).toBe(16)
  })
})

describe('dashboard', () => {
  const all = () => ['Messages analyzed', 'Confident', 'Need a second look'].map(fact)
  const chartTotal = () => within(screen.getByRole('table', { name: /^Messages analyzed each/ })).getAllByRole('cell').reduce((s, c) => s + Number(c.textContent), 0)
  const old = Date.now() - 20 * DAY

  test('the period changes totals, shares, chart and lists together', async () => {
    put({ messages: [message(1), message(2, { emotion: 'fear', trust: 'negated', at: old, text: 'older one' })], files: [file({ at: old })] })
    const user = await open('/dashboard')
    await screen.findByRole('table', { name: /^Messages analyzed each/ }, { timeout: 4000 }) // the chart loads separately
    expect([...all(), chartTotal()]).toEqual(['12', '10', '2', 12])
    expect(screen.getByRole('list', { name: 'Where they came from' })).toHaveTextContent('2 typed in the Analyzer10 from 1 batch file')
    expect(screen.getByRole('row', { name: /^Fear/ })).toHaveTextContent('91.7%')
    await user.selectOptions(screen.getByLabelText('Period'), 'Last 7 days')
    expect([...all(), chartTotal()]).toEqual(['1', '1', '0', 1])
    expect(screen.getByRole('row', { name: /^Joy/ })).toHaveTextContent('100%')
    expect(screen.queryByText('older one')).toBeNull()
    expect(screen.queryByRole('heading', { name: 'Latest batch files' })).toBeNull()
    await user.selectOptions(screen.getByLabelText('Period'), 'Last 30 days')
    expect([...all(), chartTotal()]).toEqual(['12', '10', '2', 12])
    await user.click(button('Batch files'))
    expect([...all(), chartTotal()]).toEqual(['10', '9', '1', 10])
    expect(screen.getByRole('heading', { name: 'Latest batch files' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: 'Latest single messages' })).toBeNull()
  })

  test('an empty period says so and offers the way back', async () => {
    put({ messages: [message(1, { at: old })] })
    const user = await open('/dashboard')
    await user.selectOptions(screen.getByLabelText('Period'), 'Last 7 days')
    expect(screen.getByText('Nothing was analyzed in this period.')).toBeVisible()
    expect(screen.queryByText('Sample data')).toBeNull()
    await user.click(button('Show all time'))
    expect(screen.getByLabelText('Period')).toHaveFocus()
    expect(fact('Messages analyzed')).toBe('1')
  })

  test('custom dates filter, and dates in the wrong order are explained', async () => {
    put({ messages: [message(1), message(2, { at: old })] })
    const user = await open('/dashboard')
    await user.selectOptions(screen.getByLabelText('Period'), 'Custom dates')
    expect(fact('Messages analyzed')).toBe('2')
    fireEvent.change(screen.getByLabelText('To'), { target: { value: toField(new Date(old)) } })
    expect(fact('Messages analyzed')).toBe('1')
    fireEvent.change(screen.getByLabelText('From'), { target: { value: toField(new Date()) } })
    expect(screen.getByRole('alert')).toHaveTextContent('start date')
    expect(screen.queryByText('Messages analyzed', { selector: 'dt' })).toBeNull()
  })

  test('sample data stays labelled while it is filtered', async () => {
    const user = await open('/dashboard')
    for (const period of ['Last 7 days', 'Last 90 days']) {
      await user.selectOptions(screen.getByLabelText('Period'), period)
      expect(screen.getByText('Sample data')).toBeVisible()
      expect(Number(fact('Messages analyzed'))).toBeGreaterThan(10)
    }
    expect(server.sent.every((r) => r.method === 'GET')).toBe(true)
  })
})
