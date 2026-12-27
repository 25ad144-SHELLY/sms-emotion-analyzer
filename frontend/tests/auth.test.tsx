import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { StrictMode } from 'react'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, describe, expect, test, vi } from 'vitest'
import { App } from '../src/App'
import type { Account } from '../src/api/types'
import { MAX_NAME, MAX_PASSWORD, MIN_PASSWORD } from '../src/lib/account'
import { ana, ben, happy, healthy, json } from './fixtures'
import { historyServer, message } from './historyServer'

const PASSWORD = 'correct horse battery'
const refuse = (status: number, code: string, message: string) => json({ error: { code, message } }, status)

/** A small stand-in for the backend. Like the real one, it alone knows who is logged in. */
function serve(session: Account | null = null) {
  const server = {
    session,
    histories: { [ana.id]: historyServer(), [ben.id]: historyServer() } as Record<string, ReturnType<typeof historyServer>>,
    calls: [] as { method: string; path: string; body: Record<string, string> | null; headers: Headers }[],
    /** Answers instead of the normal reply, for one path. */
    override: {} as Record<string, () => Response | Promise<Response>>,
  }
  vi.stubGlobal('fetch', vi.fn(async (path: string, init: RequestInit = {}) => {
    const body = init.body ? JSON.parse(init.body as string) : null
    const method = init.method ?? 'GET'
    if (path === '/api/health') return json(healthy)
    server.calls.push({ method, path, body, headers: new Headers(init.headers) })
    if (server.override[path]) return server.override[path]()
    if (path === '/api/auth/login') {
      if (body.password !== PASSWORD) return refuse(401, 'wrong_credentials', 'The email or password is not correct.')
      server.session = body.email === ben.email ? ben : ana
      return json(server.session)
    }
    if (path === '/api/auth/signup') {
      if (body.email === ana.email) return refuse(409, 'email_taken', 'An account with this email already exists.')
      return json(server.session = { ...ben, full_name: body.full_name, email: body.email }, 201)
    }
    if (path === '/api/auth/logout') {
      server.session = null
      return new Response(null, { status: 204 })
    }
    if (!server.session) return refuse(401, 'not_authenticated', 'Please log in.')
    if (path === '/api/auth/me' && method === 'GET') return json(server.session)
    const history = await server.histories[server.session.id]!.answer(path, init)
    if (history) return history
    if (path === '/api/predict') return json(happy)
    return json({ count: body.texts.length, results: body.texts.map((_: string, index: number) => ({ ...happy, index })) })
  }))
  return server
}

let address = ''
function Address() {
  address = useLocation().pathname
  return null
}
function open(path: string) {
  render(<StrictMode><MemoryRouter initialEntries={[path]}><Address /><App /></MemoryRouter></StrictMode>)
  return userEvent.setup()
}
const heading = (name: string) => screen.findByRole('heading', { level: 1, name })
const press = (user: ReturnType<typeof userEvent.setup>, name: string) => user.click(screen.getByRole('button', { name }))
async function logIn(user: ReturnType<typeof userEvent.setup>, email = ana.email, password = PASSWORD) {
  await user.type(screen.getByLabelText('Email'), email)
  await user.type(screen.getByLabelText('Password'), password)
  await press(user, 'Log in')
}
async function fillSignup(user: ReturnType<typeof userEvent.setup>, values: Partial<Record<'name' | 'email' | 'password' | 'confirm', string>> = {}) {
  const v = { name: 'Cleo Example', email: 'cleo@example.com', password: PASSWORD, confirm: PASSWORD, ...values }
  for (const [label, value] of [['Full name', v.name], ['Email', v.email], ['Password', v.password], ['Confirm password', v.confirm]] as const) {
    if (!value) continue
    await user.click(screen.getByLabelText(label))
    await user.paste(value) // typing the longest values one key at a time is slow
  }
  await press(user, 'Create account')
}
const sent = (server: ReturnType<typeof serve>, path: string) => server.calls.filter((c) => c.path === path)
const comeBack = () => act(async () => { window.dispatchEvent(new Event('focus')) })
afterEach(() => vi.restoreAllMocks())

describe('protected pages', () => {
  test.each(['/dashboard', '/analyze', '/explain', '/batch', '/history'])('%s leads visitors to the login page', async (path) => {
    serve()
    open(path)
    expect(await heading('Log in')).toBeVisible()
    expect(address).toBe('/login')
    expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull()
  })

  test.each([['/', 'Find the feeling in every message', '/'], ['/nowhere', 'Find the feeling in every message', '/'], ['/signup', 'Create an account', '/signup']])(
    'visitors can open %s', async (path, title, shown) => {
      serve()
      open(path)
      expect(await heading(title)).toBeVisible()
      expect(address).toBe(shown)
      expect(document.title).toBe(`${title} – EMOTIS`)
    })

  test('nothing private is shown or asked for until the server has answered', async () => {
    localStorage.setItem('emotis.history', JSON.stringify({ saving: true, files: [], messages: [message(1, { text: 'very private' })] }))
    let answer: (r: Response) => void = () => {}
    const server = serve()
    server.override['/api/auth/me'] = () => new Promise((resolve) => { answer = resolve })
    open('/history')
    expect(screen.getByRole('status')).toHaveTextContent('Opening EMOTIS')
    await act(async () => answer(refuse(401, 'not_authenticated', 'Please log in.')))
    expect(await heading('Log in')).toBeVisible()
    expect(document.body).not.toHaveTextContent('very private')
    expect(sent(server, '/api/history')).toEqual([])
  })

  test.each(['/history', '/analyze'])('a refresh keeps someone who is logged in on %s', async (path) => {
    serve(ana)
    open(path)
    await screen.findByRole('navigation', { name: 'Main' })
    expect(address).toBe(path)
    expect(screen.getByText(ana.email)).toBeInTheDocument()
  })

  test.each(['/login', '/signup'])('someone who is logged in goes from %s to the dashboard', async (path) => {
    serve(ana)
    open(path)
    expect(await heading('Dashboard')).toBeVisible()
    expect(address).toBe('/dashboard')
  })
})

describe('logging in', () => {
  test('opens the dashboard, and the password goes nowhere else', async () => {
    const server = serve()
    const user = open('/login')
    await heading('Log in')
    await logIn(user, `  ${ana.email} `)
    expect(await heading('Dashboard')).toBeVisible()
    const [call, ...more] = sent(server, '/api/auth/login')
    expect(more).toEqual([])
    expect(call!.body).toEqual({ email: ana.email, password: PASSWORD })
    expect(call!.headers.get('X-EMOTIS-Request')).toBe('1')
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toMatch(/ana@|horse|a1/)
    expect(address + document.cookie).not.toMatch(/ana@|horse/)
    await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toHaveFocus())
  })

  test('a wrong password is explained, keeps the email and can be corrected', async () => {
    serve()
    const user = open('/login')
    await heading('Log in')
    await logIn(user, ana.email, 'wrong')
    expect(await screen.findByRole('alert')).toHaveTextContent('The email or password is not correct.')
    expect(screen.getByLabelText('Email')).toHaveValue(ana.email)
    await user.clear(screen.getByLabelText('Password'))
    await user.type(screen.getByLabelText('Password'), `${PASSWORD}{Enter}`)
    expect(await heading('Dashboard')).toBeVisible()
  })

  test('mistakes are shown at their field before anything is sent', async () => {
    const server = serve()
    const user = open('/login')
    await heading('Log in')
    await user.type(screen.getByLabelText('Email'), 'ana@')
    await press(user, 'Log in')
    const email = screen.getByLabelText('Email')
    expect(email).toHaveAccessibleDescription('Enter an email address like sam@example.com.')
    expect(email).toBeInvalid()
    expect(email).toHaveFocus()
    expect(screen.getByLabelText('Password')).toHaveAccessibleDescription('Enter your password.')
    expect(sent(server, '/api/auth/login')).toEqual([])
    await user.type(email, 'example.com')
    expect(email).toBeValid()
  })

  test('shows that it is working, and a second click sends nothing', async () => {
    let answer: (r: Response) => void = () => {}
    const server = serve()
    server.override['/api/auth/login'] = () => new Promise((resolve) => { answer = resolve })
    const user = open('/login')
    await heading('Log in')
    await logIn(user)
    await user.click(await screen.findByRole('button', { name: 'Logging in' }))
    expect(sent(server, '/api/auth/login')).toHaveLength(1)
    server.session = ana
    await act(async () => answer(json(ana)))
    expect(await heading('Dashboard')).toBeVisible()
  })

  test.each([
    ['the backend is off', () => { throw new TypeError('Failed to fetch') }, 'Can’t reach the backend'],
    ['there were too many attempts', () => new Response('{}', { status: 429, headers: { 'Retry-After': '30' } }), 'Try again in 30 seconds'],
    ['the database is down', () => refuse(503, 'database_unavailable', 'x'), 'Accounts aren’t available right now'],
    ['the address is not allowed', () => refuse(403, 'forbidden_origin', 'x'), 'EMOTIS_ALLOWED_ORIGINS'],
    ['the answer makes no sense', () => json({ id: 5 }), 'The backend’s answer wasn’t understood'],
  ])('says so when %s, and keeps what was typed', async (_name, reply, text) => {
    const server = serve()
    server.override['/api/auth/login'] = reply
    const user = open('/login')
    await heading('Log in')
    await logIn(user)
    expect(await screen.findByRole('alert')).toHaveTextContent(text)
    expect(screen.getByRole('alert')).not.toHaveTextContent('Your message')
    expect(screen.getByLabelText('Password')).toHaveValue(PASSWORD)
    expect(screen.getByRole('button', { name: 'Log in' })).toBeEnabled()
  })

  test('the password can be shown and hidden again', async () => {
    serve()
    const user = open('/login')
    await heading('Log in')
    const box = screen.getByLabelText('Password')
    expect(box).toHaveAttribute('type', 'password')
    await press(user, 'Show password')
    expect(box).toHaveAttribute('type', 'text')
    expect(screen.getByRole('button', { name: 'Show password' })).toHaveAttribute('aria-pressed', 'true')
    await press(user, 'Show password')
    expect(box).toHaveAttribute('type', 'password')
  })
})

describe('signing up', () => {
  test('creates the account and opens the dashboard', async () => {
    const server = serve()
    const user = open('/')
    await user.click(await screen.findByRole('link', { name: 'Create your account' }))
    await waitFor(() => expect(screen.getByRole('heading', { level: 1, name: 'Create an account' })).toHaveFocus())
    await fillSignup(user)
    expect(await heading('Dashboard')).toBeVisible()
    expect(sent(server, '/api/auth/signup')[0]!.body).toEqual({ full_name: 'Cleo Example', email: 'cleo@example.com', password: PASSWORD })
    expect(screen.getByText('cleo@example.com')).toBeInTheDocument()
  })

  test.each([
    ['an empty name', { name: '' }, 'Full name', 'Enter your name.'],
    ['a long name', { name: 'x'.repeat(MAX_NAME + 1) }, 'Full name', 'Use at most 100 characters.'],
    ['a bad email', { email: 'cleo' }, 'Email', 'Enter an email address like sam@example.com.'],
    ['a short password', { password: 'x'.repeat(MIN_PASSWORD - 1) }, 'Password', 'Use at least 10 characters.'],
    ['a long password', { password: 'x'.repeat(MAX_PASSWORD + 1) }, 'Password', 'Use at most 128 characters.'],
    ['a different confirmation', { confirm: 'something else' }, 'Confirm password', 'The two passwords are different.'],
    ['no confirmation', { confirm: '' }, 'Confirm password', 'Enter the password again.'],
  ])('refuses %s without sending it', async (_name, change, label, message) => {
    const server = serve()
    const user = open('/signup')
    await heading('Create an account')
    await fillSignup(user, change)
    expect(screen.getByLabelText(label)).toHaveAccessibleDescription(message)
    expect(screen.getByLabelText(label)).toHaveFocus()
    expect(sent(server, '/api/auth/signup')).toEqual([])
  })

  test('says when the email already has an account', async () => {
    serve()
    const user = open('/signup')
    await heading('Create an account')
    await fillSignup(user, { email: ana.email })
    expect(await screen.findByRole('alert')).toHaveTextContent('An account with this email already exists.')
  })

  test('shows what the server refused at the right field', async () => {
    const server = serve()
    server.override['/api/auth/signup'] = () => refuse(422, 'invalid_input', 'email: must be a valid email address')
    const user = open('/signup')
    await heading('Create an account')
    await fillSignup(user)
    await waitFor(() => expect(screen.getByLabelText('Email')).toHaveAccessibleDescription('The server did not accept this: must be a valid email address.'))
    expect(screen.getByLabelText('Email')).toHaveFocus()
  })

  test('the two forms link to each other', async () => {
    serve()
    const user = open('/signup')
    await heading('Create an account')
    await user.click(within(screen.getByRole('main')).getByRole('link', { name: 'Log in' }))
    await heading('Log in')
    await user.click(screen.getByRole('link', { name: 'Create an account' }))
    expect(await heading('Create an account')).toBeVisible()
  })
})

describe('the end of a session', () => {
  test.each(['/', '/history'])('logging out on %s leads to the login page', async (path) => {
    const server = serve(ana)
    const user = open(path)
    await screen.findByRole('navigation', { name: 'Main' })
    await press(user, 'Log out')
    expect(await heading('Log in')).toBeVisible()
    expect(address).toBe('/login')
    expect(screen.getByText('You are logged out.')).toBeVisible()
    expect(document.body).not.toHaveTextContent(ana.email)
    expect(sent(server, '/api/auth/logout')[0]!.headers.get('X-EMOTIS-Request')).toBe('1')
  })

  test('a logout that failed is not shown as done', async () => {
    const server = serve(ana)
    const user = open('/history')
    await screen.findByRole('navigation', { name: 'Main' })
    server.override['/api/auth/logout'] = () => { throw new TypeError('Failed to fetch') }
    await press(user, 'Log out')
    expect(await screen.findByRole('alert')).toHaveTextContent('You are still logged in')
    expect(address).toBe('/history')
    delete server.override['/api/auth/logout']
    await press(user, 'Log out')
    expect(await heading('Log in')).toBeVisible()
  })

  test('a session that ended is noticed at the next request', async () => {
    const server = serve(ana)
    const user = open('/analyze')
    await user.type(await screen.findByLabelText('Message'), 'private words')
    server.session = null
    await press(user, 'Analyze')
    expect(await heading('Log in')).toBeVisible()
    expect(screen.getByText(/Your session has ended/)).toBeVisible()
    expect(localStorage.getItem('emotis.history')).toBeNull()
  })

  test('the next person sees nothing of the one before', async () => {
    serve(ana)
    const user = open('/batch')
    await user.upload(await screen.findByLabelText('CSV file'), new File(['text\nprivate words\n'], 'private.csv'))
    await user.click(await screen.findByRole('button', { name: 'Analyze 1 message' }))
    await screen.findByRole('heading', { name: 'Results' })
    await press(user, 'Log out')
    await heading('Log in')
    await logIn(user, ben.email)
    await heading('Dashboard')
    expect(screen.getByText(ben.email)).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Batch' }))
    expect(await screen.findByLabelText('CSV file')).toBeInTheDocument()
    expect(document.body).not.toHaveTextContent('private')
  })

  test('a new page does not take the focus from someone who is already typing', async () => {
    const frames: FrameRequestCallback[] = []
    serve(ana)
    const user = open('/history')
    await screen.findByRole('navigation', { name: 'Main' })
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((run) => frames.push(run))
    await press(user, 'Log out')
    await heading('Log in')
    await user.click(screen.getByLabelText('Email'))
    expect(frames).not.toEqual([])
    act(() => frames.forEach((run) => run(0)))
    expect(screen.getByLabelText('Email')).toHaveFocus()
  })

  test.each(['/history', '/dashboard'])('%s shows only the history of the person who is logged in', async (path) => {
    const server = serve(ana)
    server.histories[ana.id]!.messages = [message(1, { text: 'written by ana' })]
    server.histories[ben.id]!.messages = [message(2, { text: 'written by ben' })]
    const user = open(path)
    expect(await screen.findByText('written by ana')).toBeVisible()
    await press(user, 'Log out')
    await heading('Log in')
    let answer: () => void = () => {}
    const waiting = new Promise<void>((resolve) => { answer = resolve })
    const real = server.histories[ben.id]!.answer
    server.histories[ben.id]!.answer = async (...request) => { await waiting; return real(...request) }
    await logIn(user, ben.email)
    await heading('Dashboard')
    expect(document.body).not.toHaveTextContent('written by') // not even while the new one loads
    answer()
    if (path === '/history') await user.click(screen.getByRole('link', { name: 'History' }))
    expect(await screen.findByText('written by ben')).toBeVisible()
    expect(document.body).not.toHaveTextContent('written by ana')
    expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toContain('written by')
  })

  test('a message on its way to Explain is forgotten at logout', async () => {
    serve(ana)
    const { passedMessage, passMessage } = await import('../src/lib/passedMessages')
    const user = open('/history')
    await screen.findByRole('navigation', { name: 'Main' })
    passMessage('key', 'private words')
    await press(user, 'Log out')
    await heading('Log in')
    expect(passedMessage({ message: 'key' })).toBe('')
  })
})

describe('another tab', () => {
  test('logging out there is noticed when coming back', async () => {
    const server = serve(ana)
    open('/history')
    await screen.findByRole('navigation', { name: 'Main' })
    server.session = null
    await comeBack()
    expect(await heading('Log in')).toBeVisible()
  })

  test('someone else logging in there replaces the person here', async () => {
    const server = serve(ana)
    const user = open('/analyze')
    await user.type(await screen.findByLabelText('Message'), 'private words')
    server.session = ben
    await comeBack()
    expect(await screen.findByText(ben.email)).toBeInTheDocument()
    expect(screen.queryByText(ana.email)).toBeNull()
    expect(screen.getByLabelText('Message')).toHaveValue('')
  })

  test('coming back changes nothing for the same person, or while the backend is away', async () => {
    const server = serve(ana)
    const user = open('/analyze')
    await user.type(await screen.findByLabelText('Message'), 'half a mess')
    await comeBack()
    server.override['/api/auth/me'] = () => { throw new TypeError('Failed to fetch') }
    await comeBack()
    expect(sent(server, '/api/auth/me').length).toBeGreaterThanOrEqual(3)
    expect(screen.getByLabelText('Message')).toHaveValue('half a mess')
  })
})

describe('starting', () => {
  test('a backend that is off is explained, with a way to try again', async () => {
    const server = serve(ana)
    server.override['/api/auth/me'] = () => { throw new TypeError('Failed to fetch') }
    const user = open('/history')
    expect(await screen.findByRole('alert')).toHaveTextContent('Can’t reach the backend')
    expect(screen.getByRole('alert')).toHaveTextContent('--env-file .env')
    delete server.override['/api/auth/me']
    await press(user, 'Try again')
    expect(await heading('History')).toBeVisible()
    expect(address).toBe('/history')
  })

  test('GitHub Pages without a backend shows the welcome page and sends nothing', async () => {
    vi.resetModules()
    vi.stubEnv('MODE', 'pages')
    vi.stubEnv('VITE_API_URL', '')
    const server = serve()
    const { App: PagesApp } = await import('../src/App')
    render(<MemoryRouter><PagesApp /></MemoryRouter>)
    expect(await screen.findByText(/This online copy has no backend/)).toBeVisible()
    expect(screen.queryByRole('link', { name: 'Create your account' })).toBeNull()
    expect(server.calls).toEqual([])
    vi.unstubAllEnvs()
  })
})

test('the welcome face takes on the emotion that is picked', async () => {
  serve()
  const user = open('/')
  await press(user, await screen.findByRole('button', { name: 'Anger' }).then(() => 'Anger'))
  expect(document.querySelector('.face')).toHaveAttribute('data-mood', 'anger')
  expect(screen.getByRole('button', { name: 'Anger' })).toHaveAttribute('aria-pressed', 'true')
  await press(user, 'Anger')
  expect(document.querySelector('.face')).toHaveAttribute('data-mood', 'idle')
})
