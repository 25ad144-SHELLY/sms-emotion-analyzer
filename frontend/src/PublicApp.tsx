import { Navigate, Route, Routes } from 'react-router'
import { type Account, SIX_EMOTIONS } from './api/types'
import { ErrorBoundary } from './components/layout/ErrorBoundary'
import { PublicShell } from './components/layout/PublicShell'
import type { HealthState } from './hooks/useHealth'
import { useNewPage } from './hooks/useNewPage'
import { Login } from './pages/Login'
import { Signup } from './pages/Signup'
import { Welcome } from './pages/Welcome'

const NEEDS_LOGIN = ['/dashboard', '/analyze', '/explain', '/batch', '/history']

/** What people see before they log in. */
export function PublicApp({ health, why, onEnter }: {
  health: HealthState
  why: 'visitor' | 'expired' | 'left'
  onEnter: (account: Account) => void
}) {
  const pathname = useNewPage()
  return (
    <PublicShell waking={health.state === 'waking'}>
      <ErrorBoundary key={pathname}>
        <Routes>
          <Route path="/" element={<Welcome noBackend={health.state === 'no_backend'} emotions={health.health?.emotions ?? SIX_EMOTIONS} />} />
          <Route path="/login" element={<Login why={why} onEnter={onEnter} />} />
          <Route path="/signup" element={<Signup onEnter={onEnter} />} />
          {NEEDS_LOGIN.map((path) => <Route key={path} path={path} element={<Navigate to="/login" replace />} />)}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </ErrorBoundary>
    </PublicShell>
  )
}
