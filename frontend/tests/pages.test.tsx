import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { BrowserRouter } from 'react-router'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import replies from './explain-replies.json'
import { healthy, json } from './fixtures'

// The address is read when the app is loaded, so each test loads it again with other settings.
async function open(apiUrl: string) {
  vi.stubEnv('MODE', 'pages')
  vi.stubEnv('VITE_API_URL', apiUrl)
  const fetch = vi.fn(async (url: string, _init?: RequestInit) => json(url.endsWith('/api/health') ? healthy : replies.nervous))
  vi.stubGlobal('fetch', fetch)
  const { App } = await import('../src/App')
  render(<BrowserRouter basename="/sms-emotion-analyzer/"><App /></BrowserRouter>)
  return { user: userEvent.setup(), fetch }
}
beforeEach(() => {
  vi.resetModules()
  window.history.replaceState(null, '', '/sms-emotion-analyzer/')
})
afterEach(() => vi.unstubAllEnvs())

test('without a backend, GitHub Pages explains what is missing and sends nothing', async () => {
  const { user, fetch } = await open('')
  expect(await screen.findByText('Demo without a backend')).toBeInTheDocument()
  await user.type(screen.getByRole('textbox', { name: 'Your message' }), 'private words{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('This online copy can’t analyze messages yet')
  expect(screen.getByRole('link', { name: /run EMOTIS on your own computer/ })).toBeVisible()
  expect(screen.queryByText(/uvicorn/)).toBeNull()
  expect(fetch).not.toHaveBeenCalled()
})

test('with a backend, requests go to its address, and links stay under the project path', async () => {
  const { user, fetch } = await open('https://api.example/')
  await user.type(screen.getByRole('textbox', { name: 'Your message' }), 'so nervous{Enter}')
  expect(await screen.findByRole('heading', { name: 'Fear' })).toBeVisible()
  expect(new Set(fetch.mock.calls.map(([url]) => url))).toEqual(new Set(['https://api.example/api/health', 'https://api.example/api/explain']))
  await user.click(screen.getByRole('link', { name: 'History' }))
  await waitFor(() => expect(window.location.pathname).toBe('/sms-emotion-analyzer/history'))
})
