import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import { App } from './signedIn'
import type { Prediction } from '../src/api/types'
import { close, happy, healthy, json, negated, unknown } from './fixtures'

vi.mock('../src/api/history', () => import('./noHistory'))

function open(reply: (text: string) => Response | Promise<Response>, health: () => Response = () => json(healthy)) {
  const fetch = vi.fn(async (url: string, init?: RequestInit) =>
    url === '/api/health' ? health() : reply(JSON.parse(init!.body as string).text))
  vi.stubGlobal('fetch', fetch)
  render(<MemoryRouter initialEntries={['/analyze']}><App /></MemoryRouter>)
  return { user: userEvent.setup(), predictions: () => fetch.mock.calls.filter(([url]) => url === '/api/predict').length }
}
const box = () => screen.getByLabelText('Message')
const button = () => screen.getByRole('button', { name: /^Analyz/ })

async function analyze(prediction: Prediction) {
  const { user } = open(() => json(prediction))
  await user.type(box(), 'hello')
  await user.click(button())
  await screen.findByRole('heading', { name: 'Joy' })
}

test('shows a confident result with its margin and ordered scores', async () => {
  await analyze(happy)
  expect(screen.getByText('Confident')).toBeVisible()
  expect(screen.getByText('1.57')).toBeVisible()
  expect(screen.getByText('above the 0.65 threshold')).toBeVisible()
  const rows = within(screen.getByRole('table')).getAllByRole('row').slice(1).map((r) => r.textContent)
  expect(rows).toEqual(['Joy0.69', 'Anger−0.88', 'Sadness−1.15', 'Love−1.37', 'Surprise−1.44', 'Fear−1.53'])
  expect(document.body.textContent).not.toContain('%')
})

test('a negated message never looks confident', async () => {
  await analyze(negated)
  expect(screen.queryByText('Confident')).toBeNull()
  expect(screen.getByText('May be reversed')).toBeVisible()
  expect(screen.getByText('A key word may be negated')).toBeVisible()
})

test('explains a close result', async () => {
  await analyze(close)
  expect(screen.getByText('Uncertain')).toBeVisible()
  expect(screen.getByText('Best guess')).toBeVisible()
  expect(screen.getByText('Too close to call')).toBeVisible()
})

test('explains unknown words without repeating the low margin', async () => {
  await analyze(unknown)
  expect(screen.getByText('No familiar words')).toBeVisible()
  expect(screen.queryByText('Too close to call')).toBeNull()
})

test('blocks blank and overlong messages', async () => {
  const { user, predictions } = open(() => json(happy))
  expect(button()).toBeDisabled()
  await user.type(box(), '   ')
  expect(button()).toBeDisabled()
  await user.clear(box())
  await user.click(box())
  await user.paste('😭'.repeat(2000))
  expect(button()).toBeEnabled()
  await user.paste('a')
  expect(button()).toBeDisabled()
  expect(screen.getByText(/too long/)).toBeVisible()
  await user.keyboard('{Control>}{Enter}{/Control}')
  expect(predictions()).toBe(0)
})

test('scrolls to the result only when it sits below the form', async () => {
  const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
  const screenIs = (wide: boolean) => vi.spyOn(window, 'matchMedia').mockImplementation((query) =>
    ({ matches: wide && query.includes('min-width'), addEventListener() {}, removeEventListener() {} }) as unknown as MediaQueryList)
  screenIs(false)
  const { user } = open(() => json(happy))
  await user.type(box(), 'hello')
  expect(scroll).not.toHaveBeenCalled()
  await user.click(button())
  await waitFor(() => expect(scroll).toHaveBeenCalledOnce())
  screenIs(true)
  await user.click(button())
  await waitFor(() => expect(button()).toBeEnabled())
  expect(scroll).toHaveBeenCalledOnce()
})

test('submits with Ctrl+Enter', async () => {
  const { user } = open(() => json(happy))
  await user.type(box(), 'hello{Control>}{Enter}{/Control}')
  expect(await screen.findByRole('heading', { name: 'Joy' })).toBeVisible()
})

test('keeps the message and says so when the backend is offline', async () => {
  const { user } = open(() => { throw new TypeError('Failed to fetch') })
  await user.type(box(), 'hello')
  await user.click(button())
  expect(await screen.findByRole('alert')).toHaveTextContent("Can’t reach the backend")
  expect(box()).toHaveValue('hello')
  expect(button()).toBeEnabled()
})

test('a slow earlier answer never replaces a newer one', async () => {
  let finishFirst: (response: Response) => void = () => {}
  const { user } = open((text) =>
    text.includes('angry') ? new Promise((resolve) => { finishFirst = resolve }) : json(negated))
  await user.click(screen.getByRole('button', { name: /angry/ }))
  await user.click(screen.getByRole('button', { name: /not happy/ }))
  await screen.findByText('May be reversed')
  finishFirst(json(happy))
  await new Promise((r) => setTimeout(r, 20))
  expect(screen.getByText('May be reversed')).toBeVisible()
  expect(button()).toBeEnabled()
})

test.each([
  ['Model ready', () => json(healthy)],
  ['Model not loaded', () => json({ status: 'unavailable', model_loaded: false, model: null, features: null }, 503)],
  ['Backend offline', () => new Response('', { status: 500 })],
])('status badge: %s', async (label, health) => {
  open(() => json(happy), health)
  expect(await screen.findByText(label)).toBeInTheDocument()
})

test('the phone menu opens, closes with Escape and returns focus', async () => {
  const { user } = open(() => json(happy))
  await user.click(screen.getByRole('button', { name: 'Open menu' }))
  expect(screen.getByRole('button', { name: 'Close menu' })).toHaveFocus()
  await user.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).toBeNull()
  await waitFor(() => expect(screen.getByRole('button', { name: 'Open menu' })).toHaveFocus())
})
