import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { App } from '../src/App'
import { ErrorBoundary } from '../src/components/layout/ErrorBoundary'
import { countEmotions } from '../src/lib/history'
import { happy, healthy, json, negated } from './fixtures'

function open(path: string) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url === '/api/health') return json(healthy)
    const { text, texts } = JSON.parse(init!.body as string)
    if (texts) return json({ count: texts.length, results: texts.map((_: string, index: number) => ({ ...happy, index })) })
    return json(text === 'not good' ? negated : happy)
  }))
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
  return userEvent.setup()
}
const saved = (n: number) => localStorage.setItem('emotis.history', JSON.stringify({
  saving: true,
  messages: Array.from({ length: n }, (_, i) => ({ id: `${i}`, at: Date.now(), text: `message ${i}`, emotion: 'joy', trust: 'confident', margin: 1 })),
  files: [{ id: 'f', at: Date.now(), name: 'a.csv', skipped: 0, emotions: countEmotions([]) }],
}))
afterEach(() => vi.restoreAllMocks())

test.each([
  ['/', 'What does your message feel like?'], ['/dashboard', 'Dashboard'], ['/analyze', 'Analyze a message'], ['/explain', 'Explain a prediction'], ['/batch', 'Analyze a file'],
  ['/history', 'History'], ['/nowhere', 'What does your message feel like?'],
])('%s has one main heading and its own browser title', (path, title) => {
  open(path)
  expect(screen.getAllByRole('heading', { level: 1 }).map((h) => h.textContent)).toEqual([title])
  expect(document.title).toBe(`${title} – EMOTIS`)
})

test('changing page moves focus to its heading, but opening the app does not', async () => {
  const user = open('/')
  expect(document.body).toHaveFocus()
  await user.click(screen.getByRole('link', { name: 'History' }))
  await waitFor(() => expect(screen.getByRole('heading', { level: 1, name: 'History' })).toHaveFocus())
})

test('the first Tab reaches a link past the menu', async () => {
  const user = open('/analyze')
  await user.tab()
  expect(screen.getByRole('button', { name: 'Skip to content' })).toHaveFocus()
  await user.keyboard('{Enter}')
  expect(screen.getByRole('heading', { level: 1 })).toHaveFocus()
})

test('a result is announced in one short sentence', async () => {
  const user = open('/analyze')
  await user.type(screen.getByLabelText('Message'), 'not good')
  await user.click(screen.getByRole('button', { name: 'Analyze' }))
  expect(await screen.findByText('Best guess: Joy. May be reversed.')).toHaveAttribute('role', 'status')
  expect(document.querySelector('[aria-live]')).toBeNull()
})

test('removing entries keeps the keyboard in place', async () => {
  saved(3)
  const user = open('/history')
  await user.click(screen.getByRole('button', { name: 'Remove: message 1' }))
  expect(screen.getByRole('button', { name: 'Remove: message 2' })).toHaveFocus()
  await user.keyboard('{Enter}')
  expect(screen.getByRole('button', { name: 'Remove: message 0' })).toHaveFocus()
  await user.keyboard('{Enter}')
  expect(document.body).not.toHaveFocus()
})

test('focus survives each step of a batch', async () => {
  const user = open('/batch')
  await user.click(screen.getByRole('button', { name: 'Try sample messages' }))
  await waitFor(() => expect(screen.getByRole('heading', { name: 'sample.csv' })).toHaveFocus())
  await user.click(screen.getByRole('button', { name: /^Analyze 11/ }))
  await screen.findByRole('heading', { name: 'Results' })
  expect(document.body).not.toHaveFocus()
  await user.click(screen.getByRole('button', { name: 'Change file' }))
  expect(screen.getByRole('heading', { level: 1 })).toHaveFocus()
})

test('a crash shows a message instead of an empty page', () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  const Broken = () => { throw new Error('boom') }
  act(() => void render(<ErrorBoundary><Broken /></ErrorBoundary>))
  expect(screen.getByRole('alert')).toHaveTextContent('This page stopped working')
})
