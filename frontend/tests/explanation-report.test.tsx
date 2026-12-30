import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, test, vi } from 'vitest'
import type { Explanation } from '../src/api/types'
import { breakdown } from '../src/lib/contributions'
import { download } from '../src/lib/csv'
import { scoredEmotions } from '../src/lib/emotions'
import { buildExplanationReport } from '../src/lib/report'
import { formatContribution, formatScore } from '../src/lib/text'
import replies from './explain-replies.json'
import { healthy, json } from './fixtures'
import { App } from './signedIn'

vi.mock('../src/api/history', () => import('./noHistory'))
vi.mock('../src/lib/csv', async (original) => ({ ...await original<object>(), download: vi.fn() }))

const real = replies as unknown as Record<keyof typeof replies, Explanation>
const times = { received_at: '2026-06-15T10:15:30Z', analyzed_at: '2026-06-15T10:15:31Z' }
const open = (data: Explanation) =>
  new DOMParser().parseFromString(buildExplanationReport({ ...data, ...times }, new Date('2026-06-15T10:20:05Z')), 'text/html')
function rows(doc: Document, title: string) {
  const heading = [...doc.querySelectorAll('h2')].find((h) => h.textContent === title)!
  return [...heading.nextElementSibling!.querySelectorAll('tbody tr')].map((r) => [...r.children].map((c) => c.textContent))
}

describe('the explanation report', () => {
  test.each(Object.entries(real))('%s: shows the message, the reasons and the exact scores', (_name, data) => {
    const doc = open(data)
    const parts = breakdown(data, data.emotion)
    expect(doc.querySelector('h1')!.textContent!.toLowerCase()).toBe(data.emotion)
    expect(doc.querySelector('blockquote')!.textContent).toBe(data.message_parts.map((p) => p.text).join(''))
    expect(rows(doc, 'Score for each emotion')).toHaveLength(scoredEmotions(data.scores).length)
    expect(rows(doc, 'Score for each emotion')[0]).toEqual([expect.stringMatching(new RegExp(data.emotion, 'i')), formatScore(data.scores[data.emotion]!)])
    expect(rows(doc, `How the ${data.emotion} score adds up`).at(-1)).toEqual(['Final score', formatContribution(parts.final)])
    for (const c of parts.raises.slice(0, 3)) expect(doc.body.textContent).toContain(`\u201c${c.term}\u201d (${formatContribution(c.value)})`)
  })

  test('has all three times with seconds and a time zone, and says when one is missing', () => {
    const found = rows(open(real.nervous), 'Times')
    expect(found.map(([what]) => what)).toEqual(['Message received', 'Analysis finished', 'Report created'])
    expect(found[0]![1]).toMatch(/15 June 2026.*:\d\d:30 \S+/)
    expect(found[1]![1]).toMatch(/:\d\d:31 /)
    const old = buildExplanationReport({ ...real.nervous, received_at: null, analyzed_at: null }, new Date())
    expect(old).toContain('Not recorded')
  })

  test('never treats a message as HTML', () => {
    const bad = '<img src=x onerror=alert(1)>'
    const doc = open({ ...real.nervous, message_parts: [{ text: bad, terms: [] }], unknown_tokens: [bad] })
    expect(doc.querySelector('img')).toBeNull()
    expect(doc.querySelector('blockquote')!.textContent).toBe(bad)
  })
})

test('the Explain page downloads it', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => json(url === '/api/health' ? healthy : { ...real.nervous, ...times })))
  render(<MemoryRouter initialEntries={['/explain']}><App /></MemoryRouter>)
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Message'), 'hello')
  await user.click(screen.getByRole('button', { name: 'Explain' }))
  await user.click(await screen.findByRole('button', { name: 'Download report' }))
  expect(download).toHaveBeenCalledWith(`emotis-${real.nervous.emotion}-explanation.html`, expect.stringContaining('Message received'), 'text/html')
  expect(screen.getByText(/Analyzed:/)).toBeInTheDocument()
})
