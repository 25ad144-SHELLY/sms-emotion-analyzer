import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Papa from 'papaparse'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, test, vi } from 'vitest'
import { App } from './signedIn'
import type { Prediction } from '../src/api/types'
import * as csv from '../src/lib/csv'
import { SAMPLE_CSV } from '../src/lib/sampleBatch'
import { close, happy, healthy, json, negated } from './fixtures'

vi.mock('../src/api/history', () => import('./noHistory'))

const file = (content: string | Uint8Array<ArrayBuffer>, name = 'my.csv') => new File([content], name, { type: 'text/csv' })
const rowsOf = (content: string, header = true, column = 0) => csv.prepareRows(csv.parseCsv(content), header, column)

describe('reading CSV files', () => {
  test('quotes, line breaks, commas and emoji survive', () => {
    const rows = rowsOf('id,text\r\n1,"Hi, you ""there"""\r\n2,"two\nlines"\r\n3,😭 नमस्ते\r\n', true, 1)
    expect(rows.map((r) => [r.row, r.text])).toEqual([[2, 'Hi, you "there"'], [3, 'two\nlines'], [4, '😭 नमस्ते']])
  })

  test('semicolons and tabs work as separators', () => {
    expect(rowsOf('id;text\n1;hello, you', true, 1)[0]!.text).toBe('hello, you')
    expect(rowsOf('id\ttext\n1\thello, you', true, 1)[0]!.text).toBe('hello, you')
  })

  test('commas in a one-column file stay part of the message', () => {
    expect(rowsOf('text\nhello, you\nno, really, stop').map((r) => r.text)).toEqual(['hello, you', 'no, really, stop'])
  })

  test('bad rows are kept with a reason, and empty lines are ignored', () => {
    const rows = rowsOf(`id,text\n1,ok\n\n2, \n3,cut, short\n4,${'a'.repeat(2001)}\n5,${'😭'.repeat(2000)}\n`, true, 1)
    expect(rows.map((r) => [r.row, r.problem])).toEqual([
      [2, null], [4, 'No message'], [5, 'Has more columns than the first row'], [6, 'Longer than 2,000 characters'], [7, null]])
  })

  test('a file without column names', () => {
    const grid = csv.parseCsv('1,hello\n2,bye')
    expect(csv.columnNames(grid, false)).toEqual(['Column 1', 'Column 2'])
    expect(csv.prepareRows(grid, false, 1).map((r) => r.text)).toEqual(['hello', 'bye'])
  })

  test('chooses the message column', () => {
    expect(csv.guessColumn(csv.parseCsv('id,SMS,note\n1,a,a much longer note'))).toBe(1)
    expect(csv.guessColumn(csv.parseCsv('id,what they wrote\n1,hello there'))).toBe(1)
  })

  test.each([
    ['not UTF-8', file(new Uint8Array([0x74, 0x0a, 0x92, 0x0a])), /not saved as UTF-8/],
    ['an Excel workbook', file(new Uint8Array([0x50, 0x4b, 3, 4])), /Excel workbook/],
    ['empty', file(' \n'), /empty/],
    ['an open quote', file('text\n"never closed\nnext'), /quotation marks/],
    ['too many rows', file('text\n' + 'hi\n'.repeat(5001)), /more than 5,000 rows/],
  ])('refuses a file that is %s', async (_name, bad, message) => {
    await expect(csv.readCsv(bad)).rejects.toThrow(message)
  })

  test('accepts exactly 5,000 rows and a byte order mark', async () => {
    const grid = await csv.readCsv(file('\uFEFFtext\n' + 'hi\n'.repeat(5000)))
    expect([grid.length, grid[0]]).toEqual([5001, ['text']])
  })
})

describe('writing results', () => {
  const read = (content: string) => Papa.parse<Record<string, string>>(content.replace('\uFEFF', ''), { header: true }).data

  test('keeps every original row and column, in order', () => {
    const names = ['id', 'text']
    const rows = rowsOf('id,text\n7,good\n8,\n9,refused\n10,waiting\n11,a,b', true, 1)
    const out = read(csv.buildCsv(names, rows, new Map([[2, negated]]), new Map([[4, 'Not accepted by the backend']])))
    expect(out.map((r) => [r.id, r.text, r.emotis_emotion, r.emotis_note])).toEqual([
      ['7', 'good', 'joy', ''], ['8', '', '', 'Skipped: No message'], ['9', 'refused', '', 'Skipped: Not accepted by the backend'],
      ['10', 'waiting', '', 'Not analyzed'], ['11', 'a', '', 'Skipped: Has more columns than the first row']])
    expect(out[4]!['Column 3']).toBe('b')
    expect(out[0]).toMatchObject({
      emotis_runner_up: 'anger', emotis_status: 'uncertain', emotis_uncertainty_reasons: 'possible_negation', emotis_warnings: 'possible_negation', emotis_threshold: '0.648',
      emotis_margin: String(negated.confidence.margin), emotis_score_fear: String(negated.scores.fear) })
  })

  test('text cannot run as a formula, and negative scores stay numbers', () => {
    const texts = ['=1+1', '+1', '-1', '@SUM(A1)', 'fine']
    const out = read(csv.buildCsv(['text'], rowsOf('text\n' + texts.join('\n')), new Map([[2, happy]]), new Map()))
    expect(out.map((r) => r.text)).toEqual(["'=1+1", "'+1", "'-1", "'@SUM(A1)", 'fine'])
    expect(out[0]!.emotis_score_fear).toBe('-1.5329')
  })

  test('formulas are also stopped in messages with several lines and in column names', () => {
    const texts = ['=1+1\nsecond line', '@SUM(A1)\r\nmore', '\t=1', 'a normal\n=message']
    const rows = texts.map((text, i) => ({ row: i + 2, cells: [text], text, problem: null }))
    const out = Papa.parse<string[]>(csv.buildCsv(['=cmd'], rows, new Map(), new Map()).replace('\uFEFF', ''), { newline: '\r\n' }).data
    expect(out.map((r) => r[0])).toEqual(["'=cmd", "'=1+1\nsecond line", "'@SUM(A1)\r\nmore", "'\t=1", 'a normal\n=message'])
  })
})

type Reply = (texts: string[], signal: AbortSignal) => Response | Promise<Response>
const answer = (texts: string[], pick: (t: string) => Prediction = () => happy) =>
  json({ count: texts.length, results: texts.map((t, index) => ({ ...pick(t), index })) })

function open(reply: Reply = (t) => answer(t)) {
  const sent: string[][] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/health') return json(healthy)
    const { texts } = JSON.parse(init!.body as string)
    sent.push(texts)
    return reply(texts, init!.signal!)
  }))
  render(<MemoryRouter initialEntries={['/batch']}><App /></MemoryRouter>)
  return { user: userEvent.setup(), sent }
}
const many = (count: number) => file('text\n' + Array.from({ length: count }, (_, i) => `message ${i + 1}`).join('\n'))
const upload = async (user: ReturnType<typeof userEvent.setup>, f: File) => {
  await user.upload(screen.getByLabelText('CSV file'), f)
  await screen.findByLabelText('Message column')
}
const progress = () => screen.getByRole('progressbar').getAttribute('aria-valuenow')
/** A request that only ends when it is cancelled, as fetch does. */
const hang = (signal: AbortSignal) => new Promise<Response>((_, reject) => signal.addEventListener('abort', () => reject(signal.reason)))
afterEach(() => vi.useRealTimers())

test('sends valid messages in groups of 100 and shows the totals', async () => {
  const { user, sent } = open((texts) => answer(texts, (t) => (t === 'message 1' ? close : t === 'message 2' ? negated : happy)))
  await upload(user, many(250))
  await user.click(screen.getByRole('button', { name: 'Analyze 250 messages' }))
  await screen.findByRole('heading', { name: 'Results' })
  await waitFor(() => expect(screen.queryByRole('progressbar')).toBeNull())
  expect(sent.map((s) => s.length)).toEqual([100, 100, 50])
  expect(sent.flat()).toEqual(Array.from({ length: 250 }, (_, i) => `message ${i + 1}`))
  const fact = (label: string) => screen.getByText(label, { selector: 'dt' }).nextElementSibling!.textContent
  expect(['Analyzed', 'Confident', 'Uncertain', 'May be reversed', 'Skipped'].map(fact)).toEqual(['250', '248', '1', '1', '0'])
  expect(screen.getByText('Page 1 of 10')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Uncertain 1' }))
  await user.click(screen.getByRole('button', { name: 'May be reversed 1' }))
  const table = within(screen.getByRole('table', { name: 'Results for each message' }))
  expect(table.getAllByRole('row').slice(1).map((r) => r.textContent)).toEqual([
    expect.stringMatching(/message 1Explain.*JoyUncertain/), expect.stringMatching(/message 2Explain.*JoyMay be reversed/)])
})

test('cancel keeps finished results, and continue sends only the rest', async () => {
  let block = true
  const { user, sent } = open((texts, signal) => (block && texts[0] === 'message 101' ? hang(signal) : answer(texts)))
  await upload(user, many(150))
  await user.click(screen.getByRole('button', { name: /^Analyze 150/ }))
  await waitFor(() => expect(progress()).toBe('100'))
  expect(screen.getByRole('button', { name: 'Download results' })).toBeDisabled()
  await user.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.getByRole('heading', { name: 'Canceled' })).toBeVisible()
  expect(screen.getByText('100 of 150 done')).toBeVisible()
  expect(screen.getByText(/Unfinished ones are marked/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Download results' })).toBeEnabled()
  block = false
  await user.click(screen.getByRole('button', { name: 'Continue' }))
  await waitFor(() => expect(screen.queryByRole('progressbar')).toBeNull())
  expect(sent.map((s) => [s[0], s.length])).toEqual([['message 1', 100], ['message 101', 50], ['message 101', 50]])
})

test('a lost backend pauses the batch without losing results', async () => {
  let down = true
  const { user } = open((texts) => (down && texts[0] === 'message 101' ? new Response('', { status: 500 }) : answer(texts)))
  await upload(user, many(120))
  await user.click(screen.getByRole('button', { name: /^Analyze 120/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Finished results are kept')
  expect(progress()).toBe('100')
  down = false
  await user.click(screen.getByRole('button', { name: 'Continue' }))
  await waitFor(() => expect(screen.queryByRole('progressbar')).toBeNull())
  expect(screen.queryByRole('alert')).toBeNull()
})

test('one refused message does not spoil its group', async () => {
  const { user } = open((texts) =>
    texts.includes('message 7') ? json({ error: { code: 'invalid_input', message: 'x' } }, 422) : answer(texts))
  await upload(user, many(20))
  await user.click(screen.getByRole('button', { name: /^Analyze 20/ }))
  await user.click(await screen.findByText('Skipped rows (1)'))
  expect(screen.getByText('Row 8').parentElement).toHaveTextContent('Row 8: Not accepted by the backend')
  await waitFor(() => expect(screen.getByText('Analyzed').nextElementSibling).toHaveTextContent('19'))
})

test('an incomplete reply is an error, not a wrong result', async () => {
  const { user } = open((texts) => answer(texts.slice(1)))
  await upload(user, many(3))
  await user.click(screen.getByRole('button', { name: /^Analyze 3/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong')
  expect(screen.queryByRole('heading', { name: 'Results' })).toBeNull()
})

test('downloads what is on screen under a matching name', async () => {
  const save = vi.fn<(blob: Blob) => string>(() => 'blob:x')
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: save, revokeObjectURL: () => {} }))
  let name = ''
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { name = this.download })
  const { user } = open()
  await upload(user, file(SAMPLE_CSV, 'week 1.csv'))
  expect(screen.getByLabelText('Message column')).toHaveDisplayValue('message')
  await user.click(screen.getByRole('button', { name: 'Analyze 11 messages' }))
  await user.click(await screen.findByRole('button', { name: 'Download results' }))
  expect(name).toBe('week 1-emotions.csv')
  const bytes = new Uint8Array(await save.mock.calls[0]![0].arrayBuffer())
  expect(Array.from(bytes.subarray(0, 3))).toEqual([0xef, 0xbb, 0xbf]) // so that Excel reads it as UTF-8
  expect(Papa.parse(new TextDecoder().decode(bytes), { header: true }).data).toHaveLength(12)
})

test('a new column starts again, and a bad file explains itself', async () => {
  const { user } = open()
  await upload(user, file('text,other\nhello,bye'))
  await user.click(screen.getByRole('button', { name: 'Analyze 1 message' }))
  await screen.findByRole('heading', { name: 'Results' })
  await user.selectOptions(screen.getByLabelText('Message column'), 'other')
  expect(screen.queryByRole('heading', { name: 'Results' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Change file' }))
  await user.upload(screen.getByLabelText('CSV file'), file('text\n"open'))
  expect(await screen.findByRole('alert')).toHaveTextContent('quotation marks')
})

test('results stay while other pages are open', async () => {
  const { user } = open()
  await upload(user, many(2))
  await user.click(screen.getByRole('button', { name: /^Analyze 2/ }))
  await screen.findByRole('heading', { name: 'Results' })
  await user.click(screen.getByRole('link', { name: 'Analyzer' }))
  expect(screen.getByRole('heading', { name: 'Analyze a message' })).toBeVisible()
  await user.click(screen.getByRole('link', { name: 'Batch' }))
  expect(screen.getByRole('heading', { name: 'Results' })).toBeVisible()
})

describe('when the backend says there are too many requests', () => {
  const busy = (retryAfter: string) => new Response(
    JSON.stringify({ error: { code: 'rate_limited', message: 'x' } }), { status: 429, headers: { 'Retry-After': retryAfter } })
  const finished = () => waitFor(() => expect(screen.queryByRole('progressbar')).toBeNull())
  const firsts = (sent: string[][]) => sent.map((s) => s[0])

  test('waits as long as asked, then carries on without repeating finished groups', async () => {
    const times: number[] = []
    const { user, sent } = open((texts) => {
      times.push(performance.now())
      return times.length === 2 ? busy('1') : answer(texts)
    })
    await upload(user, many(250))
    await user.click(screen.getByRole('button', { name: /^Analyze 250/ }))
    expect(await screen.findByText(/continues by itself in about 1 second\./)).toBeVisible()
    expect(screen.getByText('Waiting for the backend')).toBeVisible()
    expect(progress()).toBe('100')
    await finished()
    expect(firsts(sent)).toEqual(['message 1', 'message 101', 'message 101', 'message 201'])
    expect(times[2]! - times[1]!).toBeGreaterThanOrEqual(990)
    expect(screen.getByText('Analyzed', { selector: 'dt' }).nextElementSibling).toHaveTextContent('250')
  })

  test('gives up after three retries, says so, and continues from the next row', async () => {
    let limited = true
    const { user, sent } = open((texts) => (limited && texts[0] === 'message 101' ? busy('0') : answer(texts)))
    await upload(user, many(150))
    await user.click(screen.getByRole('button', { name: /^Analyze 150/ }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Too many requests')
    expect(alert).toHaveTextContent('still too busy')
    expect(alert).toHaveTextContent('Finished results are kept')
    expect(sent).toHaveLength(5) // the first group once, the second group once plus three retries
    expect(progress()).toBe('100')
    limited = false
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    await finished()
    expect(firsts(sent.slice(5))).toEqual(['message 101'])
  })

  test('the retries start again after a success, so a long file can finish', async () => {
    let calls = 0
    const { user } = open((texts) => (++calls % 3 === 0 ? answer(texts) : busy('0')))
    await upload(user, many(500))
    await user.click(screen.getByRole('button', { name: /^Analyze 500/ }))
    await finished()
    expect(calls).toBe(15)
  })

  test('does not wait for a very long time', async () => {
    const { user, sent } = open(() => busy('3600'))
    await upload(user, many(5))
    await user.click(screen.getByRole('button', { name: /^Analyze 5/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Wait 60 minutes')
    expect(sent).toHaveLength(1)
  })

  test('cancel ends the waiting', async () => {
    let limited = true
    const { user, sent } = open((texts) => (limited ? busy('1') : answer(texts)))
    await upload(user, many(5))
    await user.click(screen.getByRole('button', { name: /^Analyze 5/ }))
    await screen.findByText('Waiting for the backend')
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.getByRole('heading', { name: 'Canceled' })).toBeVisible()
    await new Promise((r) => setTimeout(r, 1200))
    expect(sent).toHaveLength(1)
    limited = false
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    await finished()
  })

  test.each(['limit', 'cancel'])('a group that was split up keeps its finished half (%s)', async (reason) => {
    let blocked = true
    const { user, sent } = open((texts, signal) => {
      if (texts.includes('message 20') && texts.length > 1 && texts.includes('message 1')) return json({ error: { code: 'invalid_input', message: 'x' } }, 422)
      if (blocked && texts[0] === 'message 11') return reason === 'limit' ? busy('0') : hang(signal)
      return answer(texts)
    })
    await upload(user, many(20))
    await user.click(screen.getByRole('button', { name: /^Analyze 20/ }))
    await waitFor(() => expect(progress()).toBe('10'))
    if (reason === 'cancel') await user.click(screen.getByRole('button', { name: 'Cancel' }))
    const again = await screen.findByRole('button', { name: 'Continue' })
    blocked = false
    const before = sent.length
    await user.click(again)
    await finished()
    expect(sent.slice(before).flat()).toEqual(Array.from({ length: 10 }, (_, i) => `message ${i + 11}`))
  })
})

test('the Analyzer explains the limit', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => (url === '/api/health' ? json(healthy)
    : new Response('{}', { status: 429, headers: { 'Retry-After': '24' } }))))
  render(<MemoryRouter initialEntries={['/analyze']}><App /></MemoryRouter>)
  const user = userEvent.setup()
  await user.type(screen.getByRole('textbox'), 'hello')
  await user.click(screen.getByRole('button', { name: /^Analyze/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Try again in 24 seconds')
})
