import { charCount } from './text'

// The same limits as SignupRequest in backend/app/schemas.py. The server decides; these only save a trip.
export const MIN_PASSWORD = 10
export const MAX_PASSWORD = 128
export const MAX_NAME = 100

export function nameProblem(name: string): string | undefined {
  if (!name.trim()) return 'Enter your name.'
  return charCount(name.trim()) > MAX_NAME ? `Use at most ${MAX_NAME} characters.` : undefined
}

export function emailProblem(email: string): string | undefined {
  if (!email.trim()) return 'Enter your email address.'
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) ? undefined : 'Enter an email address like sam@example.com.'
}

export function passwordProblem(password: string): string | undefined {
  if (charCount(password) < MIN_PASSWORD) return `Use at least ${MIN_PASSWORD} characters.`
  return charCount(password) > MAX_PASSWORD ? `Use at most ${MAX_PASSWORD} characters.` : undefined
}
