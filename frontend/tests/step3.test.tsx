import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import { App } from '../src/App'
import type { Explanation } from '../src/api/types'
import { setSaving } from '../src/lib/history'
import replies from './explain-replies.json'
import { happy, healthy, json } from './fixtures'

const real = replies as unknown as Record<keyof typeof replies, Explanation>
const box = () => screen.getByLabelText('Message')

function open(path: string, data: Explanation = real.nervous, predict: () => Response | Promise<Response> = () => json(happy)) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) =>
    url === '/api/health' ? json(healthy) : url === '/api/predict' ? predict() : json(data)))
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
  return userEvent.setup()
}

test.each([
  ['/analyze', 'Analyze', 'Your result will appear here'], ['/explain', 'Explain', 'Your explanation will appear here'],
])('Clear on %s removes the message and the result', async (path, action, empty) => {
  const user = open(path)
  expect(screen.queryByRole('button', { name: 'Clear' })).toBeNull()
  await user.type(box(), 'hello')
  await user.click(screen.getByRole('button', { name: action }))
  await waitFor(() => expect(screen.queryByText(empty)).toBeNull())
  await user.click(screen.getByRole('button', { name: 'Clear' }))
  expect(screen.getByText(empty)).toBeVisible()
  expect(box()).toHaveValue('')
  expect(box()).toHaveFocus()
  expect(screen.queryByRole('button', { name: 'Clear' })).toBeNull()
})

test('Clear cancels a message that is still being analyzed, and nothing is saved', async () => {
  let finish: (r: Response) => void = () => {}
  const user = open('/analyze', real.nervous, () => new Promise((resolve) => { finish = resolve }))
  await user.type(box(), 'hello')
  await user.click(screen.getByRole('button', { name: 'Analyze' }))
  await user.click(screen.getByRole('button', { name: 'Clear' }))
  finish(json(happy))
  await new Promise((r) => setTimeout(r, 20))
  expect(screen.getByText('Your result will appear here')).toBeVisible()
  expect(localStorage.getItem('emotis.history') ?? '').not.toContain('hello')
})

test('the Analyzer says that messages are saved before anything is sent', async () => {
  open('/analyze')
  expect(screen.getByText(/saved in this browser only/)).toBeVisible()
  setSaving(false)
  expect(await screen.findByText(/Saving is off/)).toBeVisible()
  setSaving(true)
})

/** The highlighted words as [text, effect]. */
const marks = () => [...document.querySelectorAll('mark')].map((m) => [m.firstChild!.textContent, /raises|lowers/.exec(m.textContent!)![0]])

async function explain(data: Explanation) {
  const user = open('/explain', data)
  await user.type(box(), 'x')
  await user.click(screen.getByRole('button', { name: 'Explain' }))
  await screen.findByText('Final model score')
  return user
}

test('highlights words by their effect on the chosen emotion', async () => {
  const user = await explain(real.nervous)
  expect(marks()).toEqual([['feel', 'raises'], ['nervous', 'raises'], ['excited', 'lowers'], ['tomorrow', 'raises']])
  expect(document.querySelectorAll('mark')[1]).toHaveAttribute('title', expect.stringContaining('nervous: +1.4274'))
  // "tomorrow" adds only 0.02, so it is underlined but not filled.
  expect([...document.querySelectorAll('mark')].map((m) => !m.className.includes('bg-transparent'))).toEqual([true, true, false, false])
  await user.click(screen.getByRole('button', { name: 'Joy' }))
  expect(marks().find(([word]) => word === 'excited')).toEqual(['excited', 'raises'])
})

test('highlights nothing when the model knows no words', async () => {
  await explain(real.unknownReply)
  expect(marks()).toEqual([])
  expect(screen.getByText('No word in this message moves the joy score.')).toBeVisible()
  expect(screen.getByText(/nothing to multiply or add/)).toBeVisible()
})

test('the worked example uses the real numbers', async () => {
  await explain(real.nervous)
  const nervous = real.nervous.terms.find((t) => t.term === 'nervous')!
  const coefficient = nervous.contributions.fear / nervous.tfidf
  expect(screen.getByText(`${nervous.tfidf.toFixed(4)} × +${coefficient.toFixed(4)} = +1.4274`)).toBeVisible()
  expect(screen.getByText(/^\(−0\.7347\) \+ .* = \+1\.5606$/)).toBeVisible()
})
