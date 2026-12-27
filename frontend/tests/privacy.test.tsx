import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { BrowserRouter } from 'react-router'
import { beforeEach, expect, test, vi } from 'vitest'
import { App } from './signedIn'
import type { Explanation } from '../src/api/types'
import { forgetPassedMessages } from '../src/lib/passedMessages'
import replies from './explain-replies.json'
import { happy, healthy, json } from './fixtures'

vi.mock('../src/api/history', () => import('./noHistory'))

const SECRET = 'a made-up private message'

beforeEach(() => {
  window.history.replaceState(null, '', '/analyze')
  vi.stubGlobal('fetch', vi.fn(async (url: string) =>
    json(url === '/api/health' ? healthy : url === '/api/predict' ? happy : replies.nervous as unknown as Explanation)))
})

/** Uses the browser's real history, which the other tests replace with one in memory. */
async function analyzeThenExplain() {
  const user = userEvent.setup()
  render(<BrowserRouter><App /></BrowserRouter>)
  await user.type(screen.getByLabelText('Message'), SECRET)
  await user.click(screen.getByRole('button', { name: 'Analyze' }))
  await user.click(await screen.findByRole('link', { name: /See which words/ }))
  await screen.findByText('Final model score')
}

test('the message reaches the Explain page but not the browser history', async () => {
  await analyzeThenExplain()
  expect(screen.getByLabelText('Message')).toHaveValue(SECRET)
  expect(window.location.pathname).toBe('/explain')
  expect(window.location.href + JSON.stringify(window.history.state)).not.toContain('private')
})

test('going back to an explained message still shows it, until the history is cleared', async () => {
  await analyzeThenExplain()
  cleanup()
  const first = render(<BrowserRouter><App /></BrowserRouter>)
  expect(await screen.findByLabelText('Message')).toHaveValue(SECRET)
  first.unmount()
  forgetPassedMessages() // clearing the history does this
  render(<BrowserRouter><App /></BrowserRouter>)
  expect(screen.getByLabelText('Message')).toHaveValue('')
  expect(screen.getByText('Your explanation will appear here')).toBeVisible()
})
