import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'
import { App } from './signedIn'
import { HOME_EXAMPLES } from '../src/lib/homeExamples'
import replies from './explain-replies.json'
import { healthy, json } from './fixtures'

vi.mock('../src/api/history', () => import('./noHistory'))

function open(reply: () => Response | Promise<Response> = () => json(replies.nervous)) {
  const fetch = vi.fn(async (url: string, _init?: RequestInit) => (url === '/api/health' ? json(healthy) : reply()))
  vi.stubGlobal('fetch', fetch)
  render(<MemoryRouter initialEntries={['/']}><App /></MemoryRouter>)
  const sent = () => fetch.mock.calls.filter(([url]) => url !== '/api/health').map(([url, init]) => [url, JSON.parse(init!.body as string).text])
  return { user: userEvent.setup(), sent }
}
const box = () => screen.getByRole('textbox', { name: 'Your message' })
const mood = () => document.querySelector('.face')!.getAttribute('data-mood')
const stage = () => within(screen.getByRole('group', { name: 'Pick an emotion to see an example' }))

test('typing a message and pressing Enter shows its emotion, and the face takes it on', async () => {
  const { user, sent } = open()
  expect(mood()).toBe('idle')
  expect(screen.getByRole('button', { name: 'Find the emotion' })).toBeDisabled()
  await user.type(box(), 'so nervous{Enter}')
  expect(await screen.findByRole('heading', { name: 'Fear' })).toBeVisible()
  expect(sent()).toEqual([['/api/explain', 'so nervous']])
  expect(mood()).toBe('fear')
  expect(screen.getByText(/^(Main emotion|Best guess): Fear\./)).toHaveAttribute('role', 'status')
  expect(document.body.textContent).not.toContain('%')
})

test('every emotion can be tapped to try its example', async () => {
  const { user, sent } = open()
  expect(stage().getAllByRole('button')).toHaveLength(6)
  await user.click(stage().getByRole('button', { name: 'Fear. Try an example' }))
  expect(box()).toHaveValue(HOME_EXAMPLES.fear)
  expect(sent()).toEqual([['/api/explain', HOME_EXAMPLES.fear]])
  // After a result, each emotion also shows its score.
  expect(await stage().findByRole('button', { name: /^Fear, score [\d.]+\. Try an example$/ })).toBeVisible()
})

test('the tricky example is never shown as certain', async () => {
  const { user } = open(() => json(replies.negatedReply))
  await user.click(screen.getByRole('button', { name: 'Try to trick it' }))
  expect(await screen.findByText('May be reversed')).toBeVisible()
  expect(screen.getByText('A key word may be negated')).toBeVisible()
  expect(screen.queryByText('Confident')).toBeNull()
  expect(document.querySelector('.face')).toHaveAttribute('data-unsure', 'true')
})

test('on a narrow screen the page scrolls to the face when it reacts', async () => {
  const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
  vi.spyOn(window, 'matchMedia').mockImplementation(() => ({ matches: false, addEventListener() {}, removeEventListener() {} }) as unknown as MediaQueryList)
  const { user } = open()
  expect(scroll).not.toHaveBeenCalled()
  await user.type(box(), 'so nervous{Enter}')
  await waitFor(() => expect(scroll).toHaveBeenCalledOnce())
  expect((scroll.mock.contexts[0] as Element).querySelector('.face')).not.toBeNull()
})

test('nothing tried on the home page is saved', async () => {
  const { user } = open()
  await user.type(box(), 'private words{Enter}')
  await screen.findByRole('heading', { name: 'Fear' })
  expect(JSON.stringify({ ...localStorage })).not.toContain('private words')
})

test('says so when the backend is offline, and keeps the message', async () => {
  const { user } = open(() => { throw new TypeError('no connection') })
  await user.type(box(), 'hello{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('Can’t reach the backend')
  expect(box()).toHaveValue('hello')
  await waitFor(() => expect(mood()).toBe('idle'))
})
