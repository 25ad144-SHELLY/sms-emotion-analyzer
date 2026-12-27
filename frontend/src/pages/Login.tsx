import { Link } from 'react-router'
import { login } from '../api/auth'
import type { Account } from '../api/types'
import { AccountForm, type FormField } from '../components/AccountForm'
import { emailProblem } from '../lib/account'

const FIELDS: FormField[] = [
  { name: 'email', label: 'Email', type: 'email', autoComplete: 'username' },
  { name: 'password', label: 'Password', type: 'password', autoComplete: 'current-password' },
]
const NOTICE = { visitor: undefined, expired: 'Your session has ended. Log in again to continue.', left: 'You are logged out.' }

export function Login({ why, onEnter }: { why: keyof typeof NOTICE; onEnter: (account: Account) => void }) {
  return (
    <AccountForm
      title="Log in" intro="Welcome back. Your results are waiting." fields={FIELDS} notice={NOTICE[why]}
      check={(v) => ({ email: emailProblem(v.email!), password: v.password ? undefined : 'Enter your password.' })}
      action="Log in" busyAction="Logging in" send={(v) => login(v.email!.trim(), v.password!)} onEnter={onEnter}
    >
      New here?{' '}
      <Link to="/signup" className="inline-flex min-h-6 items-center font-medium text-soft underline underline-offset-4 hover:text-ink">Create an account</Link>
    </AccountForm>
  )
}
