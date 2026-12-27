import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { BrowserRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import replies from './explain-replies.json'
import { healthy, json } from './fixtures'

vi.mock('../src/api/history', () => import('./noHistory'))

// The address is read when the app is loaded, so each test loads it again with other settings.
async function open(apiUrl: string) {
  vi.stubEnv('MODE', 'pages')
  vi.stubEnv('VITE_API_URL', apiUrl)
  const fetch = vi.fn(async (url: string, _init?: RequestInit) => json(url.endsWith('/api/health') ? healthy : replies.nervous))
  vi.stubGlobal('fetch', fetch)
  const { App } = await import('./signedIn')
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

describe('the privacy note', () => {
  const NOTE = /sent to an online server to be analyzed.*leave out private details/
  const PAGES = [['', 'Your message'], ['analyze', 'Message'], ['explain', 'Message'], ['batch', null]] as const

  test.each(PAGES)('is on /%s with a hosted backend, before anything is sent', async (path, box) => {
    window.history.replaceState(null, '', `/sms-emotion-analyzer/${path}`)
    const { fetch } = await open('https://api.example')
    expect(screen.getByText(NOTE)).toBeVisible()
    if (box) expect(screen.getByRole('textbox', { name: box })).toHaveAccessibleDescription(NOTE)
    expect(fetch.mock.calls.every(([url]) => url.endsWith('/api/health'))).toBe(true)
  })

  test.each(PAGES)('is not on /%s without one', async (path) => {
    window.history.replaceState(null, '', `/sms-emotion-analyzer/${path}`)
    await open('')
    expect(screen.queryByText(NOTE)).toBeNull()
  })

  test('stays on the Batch page after a file is chosen', async () => {
    window.history.replaceState(null, '', '/sms-emotion-analyzer/batch')
    const { user } = await open('https://api.example')
    await user.upload(screen.getByLabelText('CSV file'), new File(['text\nhello'], 'a.csv', { type: 'text/csv' }))
    expect(await screen.findByRole('button', { name: 'Analyze 1 message' })).toBeVisible()
    expect(screen.getByText(NOTE)).toBeVisible()
  })
})
