import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Papa from 'papaparse'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { isHealth, isPrediction, isSavedHistory } from '../src/api/check'
import { EMOTIONS, type Explanation, type Health, type Prediction, type Scores, SIX_EMOTIONS } from '../src/api/types'
import { EMOTION_VIEW } from '../src/lib/emotions'
import { buildCsv, parseCsv, prepareRows } from '../src/lib/csv'
import { countEmotions } from '../src/lib/history'
import { readOldHistory } from '../src/lib/oldHistory'
import { buildReport } from '../src/lib/report'
import { emotionMix, totals } from '../src/lib/summary'
import replies from './explain-replies.json'
import { happy, healthy, healthyV3, json, plain } from './fixtures'
import { historyServer, message, savedFile } from './historyServer'
import { App } from './signedIn'

const NAMES = EMOTIONS.map((e) => EMOTION_VIEW[e].label)
const SIX_NAMES = SIX_EMOTIONS.map((e) => EMOTION_VIEW[e].label)
const joy = replies.newJob as unknown as Explanation
/** The real reply of V2 with a made-up seventh emotion, which wins. */
const withNeutral = (s: Scores, neutral: number): Scores => ({ ...s, neutral })
const neutralReply: Explanation = {
  ...joy, emotion: 'neutral', runner_up: 'joy', scores: withNeutral(joy.scores, 3), intercepts: withNeutral(joy.intercepts, 3),
  omitted_contributions: withNeutral(joy.omitted_contributions, 0),
  terms: joy.terms.map((t) => ({ ...t, contributions: withNeutral(t.contributions, 0) })),
}

let server = historyServer()
beforeEach(() => { server = historyServer() })

function open(path: string, health: Health, prediction: Prediction = plain, explanation: Explanation = neutralReply) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/health') return json(health)
    if (url === '/api/predict') return json(prediction)
    if (url === '/api/explain') return json(explanation)
    if (url === '/api/batch-predict') {
      const { texts } = JSON.parse(init!.body as string) as { texts: string[] }
      return json({ count: texts.length, results: texts.map((t, index) => ({ ...(t.includes('plain') ? prediction : happy), index })) })
    }
    return (await server.answer(url, init))!
  }))
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
  return userEvent.setup()
}
const rowNames = (table: HTMLElement) => within(table).getAllByRole('rowheader').map((h) => h.textContent)
const options = (label: string) => within(screen.getByLabelText(label)).getAllByRole('option').map((o) => o.textContent)

describe('replies', () => {
  test('six or seven scores are accepted, but not a broken neutral', () => {
    expect([happy, plain].map(isPrediction)).toEqual([true, true])
    expect(isPrediction({ ...plain, scores: { ...plain.scores, neutral: 'high' } })).toBe(false)
    expect(isPrediction({ ...plain, scores: { neutral: 1 } })).toBe(false)
  })
  test('health may name the emotions', () => {
    const { emotions: _, ...older } = healthy
    expect([older, healthy, healthyV3].map(isHealth)).toEqual([true, true, true])
    expect(isHealth({ ...healthy, emotions: ['bored'] })).toBe(false)
  })
  test('saved history can hold neutral', () => {
    const at = new Date().toISOString()
    const saved = { id: 'a', created_at: at, text: 'x', emotion: 'neutral', trust: 'confident', margin: 1 }
    expect(isSavedHistory({ saving: true, messages: [saved], files: [{ id: 'f', created_at: at, name: 'a', skipped: 0, emotions: countEmotions([]) }] })).toBe(true)
  })
})

test('file totals from a backend without neutral still show', async () => {
  const { neutral: _, ...six } = savedFile().emotions
  server = historyServer({ files: [savedFile({ emotions: six as ReturnType<typeof countEmotions> })] })
  open('/dashboard', healthy)
  expect(rowNames(await screen.findByRole('table', { name: 'Messages for each emotion' }))).toEqual(['Fear', ...SIX_NAMES.filter((n) => n !== 'Fear')])
})

describe('with a model that knows neutral', () => {
  test('analyzer', async () => {
    const user = open('/analyze', healthyV3)
    expect(await screen.findByText(/chooses between sadness, joy, love, anger, fear, surprise and neutral\. It ignores emoji/)).toBeVisible()
    await user.type(screen.getByLabelText('Message'), 'plain')
    await user.click(screen.getByRole('button', { name: 'Analyze' }))
    const scores = await screen.findByRole('table', { name: /Score for each emotion/ })
    expect(rowNames(scores)).toHaveLength(7)
    expect(rowNames(scores)[0]).toBe('Neutral')
  })

  test('home: seven emotions around the face, and the face shows neutral', async () => {
    const user = open('/', healthyV3)
    const stage = screen.getByRole('group', { name: 'Pick an emotion to see an example' })
    await user.click(await within(stage).findByRole('button', { name: /^Neutral/ }))
    expect(await within(stage).findByRole('button', { name: /^Neutral, score 3/ })).toBeVisible()
    expect(within(stage).getAllByRole('button')).toHaveLength(7)
    expect(document.querySelector('[data-mood=neutral]')).not.toBeNull()
    expect(screen.getByText(/one of seven emotions, including neutral/)).toBeVisible()
  })

  test('explain: neutral can be chosen and adds up', async () => {
    const user = open('/explain', healthyV3)
    await user.type(screen.getByLabelText('Message'), 'plain')
    await user.click(screen.getByRole('button', { name: 'Explain' }))
    const picker = await screen.findByRole('group', { name: 'Show contributions for' })
    expect(within(picker).getAllByRole('button').map((b) => b.textContent)).toEqual([...SIX_NAMES, 'Neutral (predicted)'])
    expect(screen.getByText('Final model score').nextElementSibling!.textContent).toBe('+3.0000')
  })

  test('batch, dashboard and history count neutral', async () => {
    server = historyServer({
      messages: [message(1, { emotion: 'neutral', text: 'plain' }), message(2)],
      files: [savedFile({ emotions: { ...countEmotions([]), neutral: { count: 4, sure: 3 } } })],
    })
    expect(totals(emotionMix({ saving: true, messages: server.messages, files: server.files }, 'all'))).toEqual({ count: 6, sure: 5 })
    const user = open('/history', healthyV3)
    await user.selectOptions(await screen.findByLabelText('Emotion'), 'Neutral')
    expect(screen.getByRole('button', { name: 'Remove: plain' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Remove: message 2' })).toBeNull()
    await user.click(screen.getByRole('link', { name: 'Dashboard' }))
    expect(rowNames(await screen.findByRole('table', { name: 'Messages for each emotion' }))[0]).toBe('Neutral')
  })

  test('batch results, and the totals that are saved', async () => {
    const user = open('/batch', healthyV3)
    await user.upload(screen.getByLabelText('CSV file'), new File(['text\nplain one\nother\nplain two'], 'a.csv', { type: 'text/csv' }))
    await user.click(await screen.findByRole('button', { name: 'Analyze 3 messages' }))
    await screen.findByRole('heading', { name: 'Results' })
    expect(rowNames(await screen.findByRole('table', { name: 'Messages for each emotion' }))[0]).toBe('Neutral')
    expect(options('Emotion')).toEqual(['All', ...NAMES])
    await vi.waitFor(() => expect(server.files[0]?.emotions.neutral).toEqual({ count: 2, sure: 2 }))
  })
})

describe('with the six-emotion model', () => {
  test('neutral is not offered', async () => {
    server = historyServer({ messages: [message(1)] })
    const user = open('/analyze', healthy, happy)
    expect(await screen.findByText(/fear and surprise\. It has no neutral option and ignores emoji/)).toBeVisible()
    await user.type(screen.getByLabelText('Message'), 'hello')
    await user.click(screen.getByRole('button', { name: 'Analyze' }))
    expect(rowNames(await screen.findByRole('table', { name: /Score for each emotion/ }))).not.toContain('Neutral')
    await user.click(screen.getByRole('link', { name: 'History' }))
    await screen.findByLabelText('Emotion')
    expect(options('Emotion')).toEqual(['All', ...SIX_NAMES])
    await user.click(screen.getByRole('link', { name: 'Home' }))
    expect(within(screen.getByRole('group', { name: 'Pick an emotion to see an example' })).getAllByRole('button')).toHaveLength(6)
  })
})

describe('downloads', () => {
  const rows = prepareRows(parseCsv('text\na\nb'), true, 0)
  const csvOf = (...p: Prediction[]) => Papa.parse<Record<string, string>>(
    buildCsv(['text'], rows, new Map(p.map((x, i) => [i + 2, x])), new Map()), { header: true })
  test('the CSV has a neutral score only if the model gave one', () => {
    expect(csvOf(happy, happy).meta.fields).not.toContain('emotis_score_neutral')
    const { data } = csvOf(plain, happy)
    expect(data.map((d) => [d.emotis_emotion, d.emotis_score_neutral])).toEqual([['neutral', '2.2573'], ['joy', '']])
  })
  test('the summary for printing counts neutral and describes the right model', () => {
    const report = (predictions: Prediction[]) => buildReport({
      name: 'a.csv', column: 'text', sample: false, rowCount: predictions.length, predictions, skipped: [], at: new Date(2026, 0, 2) })
    expect(report([plain, plain, happy])).toMatch(/<th scope="row">Neutral<\/th><td>2<\/td><td>66\.7%<\/td>/)
    expect(report([plain])).toContain('one of seven emotions, including neutral')
    expect(report([happy])).toContain('one of six emotions and has no neutral option')
    expect(report([happy])).not.toContain('>Neutral<')
  })
})

test('a history from before there were accounts has no neutral and can still be read', () => {
  const { neutral: _, ...six } = countEmotions([{ emotion: 'joy', trust: 'confident' }])
  localStorage.setItem('emotis.history', JSON.stringify({ messages: [], files: [{ name: 'old.csv', at: Date.UTC(2025, 1), skipped: 0, emotions: six }] }))
  expect(readOldHistory()!.files[0]!.emotions).toEqual({ ...six, neutral: { count: 0, sure: 0 } })
})
