import { useCallback } from 'react'
import { useNavigate } from 'react-router'
import { logout } from './api/auth'
import { Starting } from './components/layout/Starting'
import { useAuth } from './hooks/useAuth'
import { useHealth } from './hooks/useHealth'
import { PublicApp } from './PublicApp'
import { SignedInApp } from './SignedInApp'

/** Shows nothing private until the server has said who is logged in. The server checks every request as well. */
export function App() {
  const health = useHealth()
  const { state, retry, enter, leave } = useAuth()
  const navigate = useNavigate()
  const logOut = useCallback(async () => {
    await logout()
    leave()
    void navigate('/login', { replace: true })
  }, [leave, navigate])

  if (state.status === 'in') return <SignedInApp key={state.account.id} account={state.account} health={health} onLogOut={logOut} />
  if (state.status === 'out') return <PublicApp health={health} why={state.why} onEnter={enter} />
  return <Starting waking={health.state === 'waking'} error={state.status === 'failed' ? state.error : null} onRetry={retry} />
}
