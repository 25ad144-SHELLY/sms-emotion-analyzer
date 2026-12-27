import { isAccount } from './check'
import { checked, fail, request } from './client'
import type { Account } from './types'

/** Who is logged in. The session itself is in a cookie that this code cannot read. */
export async function getMe(signal?: AbortSignal): Promise<Account | null> {
  const { status, body } = await request('GET', '/api/auth/me', undefined, signal)
  if (status === 401) return null
  return status === 200 ? checked(body, isAccount) : fail(status, body)
}

async function enter(path: string, payload: object): Promise<Account> {
  const { status, body } = await request('POST', path, payload)
  return status === 200 || status === 201 ? checked(body, isAccount) : fail(status, body)
}

export const login = (email: string, password: string) => enter('/api/auth/login', { email, password })
export const signup = (full_name: string, email: string, password: string) =>
  enter('/api/auth/signup', { full_name, email, password })

/** Ends the session on the server. Until that worked, the person is still logged in. */
export async function logout(): Promise<void> {
  const { status, body } = await request('POST', '/api/auth/logout')
  if (status !== 204) fail(status, body)
}
