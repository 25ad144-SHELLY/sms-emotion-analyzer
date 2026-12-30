import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, test, vi } from 'vitest'
import { App } from './signedIn'
import type { Explanation } from '../src/api/types'
import { ContributionTooltip } from '../src/components/charts/ContributionChart'
import { breakdown, strongest } from '../src/lib/contributions'
import { scoredEmotions } from '../src/lib/emotions'
import { formatContribution } from '../src/lib/text'
// Unedited replies from the real /api/explain endpoint, for made-up messages.
import replies from './explain-replies.json'
import { happy, healthy, json } from './fixtures'

vi.mock('../src/api/history', () => import('./noHistory'))

const real = replies as unknown as Record<keyof typeof replies, Explanation>

function open(reply: () => Response, path = '/explain') {
  const fetch = vi.fn(async (url: string, _init?: RequestInit) =>
    url === '/api/health' ? json(healthy) : url === '/api/predict' ? json(happy) : reply())
  vi.stubGlobal('fetch', fetch)
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
  return { user: userEvent.setup(), sent: () => fetch.mock.calls.filter(([url]) => url === '/api/explain').map(([, init]) => JSON.parse(init!.body as string)) }
}

async function explainMessage(data: Explanation) {
  const page = open(() => json(data))
  await page.user.type(screen.getByLabelText('Message'), 'hello')
  await page.user.click(screen.getByRole('button', { name: 'Explain' }))
  await screen.findByText('Final model score')
  return page
}
/** Reads the table as { "Raise the joy score": [[term, weight, contribution], ...], ... }. */
function table() {
  const groups: Record<string, string[][]> = {}
  for (const body of within(screen.getByRole('table')).getAllByRole('rowgroup').slice(1)) {
    const [head, ...rows] = within(body).getAllByRole('row')
    groups[head!.textContent!.replace(/ \(\d+\)$/, '')] = rows.map((r) => [...r.children].map((c) => c.textContent!))
  }
  return groups
}
const sumRow = (label: string) => screen.getByText(label, { exact: false, selector: 'dt' }).nextElementSibling!.textContent

describe('breakdown', () => {
  test.each(Object.entries(real))('%s: the parts add up to the backend score for every emotion', (_name, data) => {
    for (const emotion of scoredEmotions(data.scores)) {
      const p = breakdown(data, emotion)
      expect(p.start + p.raisedBy + p.loweredBy + p.omitted).toBeCloseTo(data.scores[emotion]!, 10)
      expect(p.raises.every((c) => c.value > 0) && p.lowers.every((c) => c.value < 0)).toBe(true)
    }
  })

  test('the chart takes the strongest terms in either direction', () => {
    const items = strongest(breakdown(real.nervous, 'fear'), 3)
    expect(items.map((i) => i.term)).toEqual(['nervous', 'but', 'tomorrow'])
  })
})

test('formats contributions with their sign', () => {
  expect([1.06894, -0.0516, 0, -0.00001].map(formatContribution)).toEqual(['+1.0689', '−0.0516', '0.0000', '0.0000'])
})

test('shows the real contributions, intercept and final score', async () => {
  const { sent } = await explainMessage(real.nervous)
  expect(sent()).toEqual([{ text: 'hello', top_n: null }])
  expect(screen.getByRole('heading', { name: 'Fear' })).toBeVisible()
  const term = (name: string) => real.nervous.terms.find((t) => t.term === name)!
  const row = (name: string) => [name, term(name).tfidf.toFixed(4), formatContribution(term(name).contributions.fear)]
  expect(table()).toEqual({
    'Raise the fear score': [row('nervous'), row('but')],
    'Lower the fear score': [row('tomorrow'), row('excited'), row('feel'), row('i'), row('about')],
  })
  expect(sumRow('Starting score')).toBe('−0.9200')
  expect(sumRow('Final model score')).toBe('+0.8156')
})

test('switches to another emotion', async () => {
  const { user } = await explainMessage(real.nervous)
  expect(screen.getByRole('button', { name: 'Fear (predicted)', pressed: true })).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Joy' }))
  expect(Object.keys(table())).toEqual(['Raise the joy score', 'Lower the joy score'])
  expect(sumRow('Final model score')).toBe(formatContribution(real.nervous.scores.joy))
  expect(screen.getByRole('heading', { name: 'Fear' })).toBeVisible() // the prediction itself does not change
})

test('says so when no word lowers the score, and keeps the negation warning', async () => {
  const terms = real.negatedReply.terms.filter((t) => t.contributions.joy > 0)
  await explainMessage({ ...real.negatedReply, terms })
  expect(table()['Lower the joy score']).toEqual([['No words lower the joy score.']])
  expect(screen.getByText('May be reversed')).toBeVisible()
  expect(screen.getByText('A key word may be negated')).toBeVisible()
})

test('an uncertain result is marked as a guess', async () => {
  await explainMessage(real.thanks)
  expect(screen.getByText('Uncertain')).toBeVisible()
  expect(screen.getByText('Too close to call')).toBeVisible()
})

test('without anything the model can use, no contributions are invented', async () => {
  await explainMessage(real.emojiReply)
  expect(screen.getByText('No familiar words')).toBeVisible()
  expect(screen.queryByRole('table')).toBeNull()
  expect(screen.getByText(/no contributions to show/)).toBeVisible()
  expect(sumRow('Final model score')).toBe(sumRow('Starting score'))
})

test('unknown words are listed, and the small effect of their letters is shown', async () => {
  await explainMessage(real.unknownReply)
  expect(screen.getByText('No familiar words')).toBeVisible()
  expect(screen.getByRole('table')).toHaveTextContent('qwerty')
  expect(screen.getByText('asdfgh', { selector: 'li' })).toBeVisible()
  expect(screen.getByText('qwerty', { selector: 'li' })).toBeVisible()
})

test('explains how to read the numbers', async () => {
  await explainMessage(real.newJob)
  for (const term of ['Positive (+)', 'Negative (−)', 'Not a probability']) expect(screen.getByText(term)).toBeVisible()
})

test('long lists open on request', async () => {
  const [first] = real.negatedReply.terms
  const terms = Array.from({ length: 12 }, (_, i) => ({ ...first!, term: `word${i}` }))
  const { user } = await explainMessage({ ...real.negatedReply, terms })
  expect(table()['Raise the joy score']).toHaveLength(9) // 8 words and the button
  await user.click(screen.getByRole('button', { name: 'Show all 12' }))
  expect(table()['Raise the joy score']).toHaveLength(13)
  expect(screen.getByText('The 10 strongest of 12. The table lists them all.')).toBeVisible()
})

test('terms the backend leaves out are shown as one real total', async () => {
  const omitted = { ...real.nervous.omitted_contributions, fear: 0.25 }
  await explainMessage({ ...real.nervous, omitted_terms: 3, omitted_contributions: omitted })
  expect(sumRow('3 more words, not listed')).toBe('+0.2500')
})

test('the tooltip gives the exact value and direction', () => {
  render(<ContributionTooltip item={{ term: 'feel', tfidf: 0.3, value: -0.29473 }} emotion="fear" />)
  expect(document.body).toHaveTextContent('feelLowers the fear score: −0.2947TF-IDF weight: 0.3000')
})

test.each([
  ['offline', () => new Response('', { status: 500 }), "Can’t reach the backend"],
  ['model not loaded', () => json({ error: { code: 'model_unavailable', message: 'x' } }, 503), "The model isn’t loaded"],
  ['invalid', () => json({ error: { code: 'invalid_input', message: 'text: contains invalid Unicode' } }, 422), 'text: contains invalid Unicode'],
  ['internal error', () => json({ error: { code: 'internal_error', message: 'x' } }, 500), 'Something went wrong'],
])('backend error: %s', async (_name, reply, message) => {
  const { user } = open(reply)
  await user.type(screen.getByLabelText('Message'), 'hello')
  await user.click(screen.getByRole('button', { name: 'Explain' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(message)
  expect(screen.getByLabelText('Message')).toHaveValue('hello')
  expect(screen.queryByText('Final model score')).toBeNull()
})

test('the Analyzer hands its message over', async () => {
  const { user, sent } = open(() => json(real.negatedReply), '/analyze')
  await user.type(screen.getByLabelText('Message'), 'my message')
  await user.click(screen.getByRole('button', { name: 'Analyze' }))
  await user.click(await screen.findByRole('link', { name: /See which words/ }))
  await screen.findByText('Final model score')
  await waitFor(() => expect(sent().at(-1)).toEqual({ text: 'my message', top_n: null }))
  expect(screen.getByLabelText('Message')).toHaveValue('my message')
})
