import { Link } from 'react-router'
import { signup } from '../api/auth'
import type { Account } from '../api/types'
import { AccountForm, type FormField } from '../components/AccountForm'
import { emailProblem, MIN_PASSWORD, nameProblem, passwordProblem } from '../lib/account'

const FIELDS: FormField[] = [
  { name: 'full_name', label: 'Full name', type: 'text', autoComplete: 'name' },
  { name: 'email', label: 'Email', type: 'email', autoComplete: 'username' },
  { name: 'password', label: 'Password', type: 'password', autoComplete: 'new-password', hint: `At least ${MIN_PASSWORD} characters. It can’t be reset, so keep it somewhere safe.` },
  { name: 'confirm', label: 'Confirm password', type: 'password', autoComplete: 'new-password' },
]

export function Signup({ onEnter }: { onEnter: (account: Account) => void }) {
  return (
    <AccountForm
      title="Create an account" intro="Your own history and dashboard, which no other user can see." fields={FIELDS}
      check={(v) => ({
        full_name: nameProblem(v.full_name!), email: emailProblem(v.email!), password: passwordProblem(v.password!),
        confirm: !v.confirm ? 'Enter the password again.' : v.confirm === v.password ? undefined : 'The two passwords are different.',
      })}
      action="Create account" busyAction="Creating account" send={(v) => signup(v.full_name!.trim(), v.email!.trim(), v.password!)} onEnter={onEnter}
    >
      Already have an account?{' '}
      <Link to="/login" className="inline-flex min-h-6 items-center font-medium text-soft underline underline-offset-4 hover:text-ink">Log in</Link>
    </AccountForm>
  )
}
