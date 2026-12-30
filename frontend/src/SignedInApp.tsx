import { Navigate, Route, Routes } from 'react-router'
import { type Account, SIX_EMOTIONS } from './api/types'
import { AppShell } from './components/layout/AppShell'
import { ErrorBoundary } from './components/layout/ErrorBoundary'
import { useBatch } from './hooks/useBatch'
import type { HealthState } from './hooks/useHealth'
import { useHistory } from './hooks/useHistory'
import { useNewPage } from './hooks/useNewPage'
import { Analyzer } from './pages/Analyzer'
import { Batch } from './pages/Batch'
import { Dashboard } from './pages/Dashboard'
import { Explain } from './pages/Explain'
import { History } from './pages/History'
import { Home } from './pages/Home'

interface Props {
  account: Account
  health: HealthState & { recheck: () => void }
  onLogOut: () => Promise<void>
}

/** Everything that needs a login. App gives it the account's id as its key, so the next person starts with a fresh one. */
export function SignedInApp({ account, health, onLogOut }: Props) {
  // Kept here so that a batch keeps running, and its results stay, while other pages are open.
  const history = useHistory()
  const batch = useBatch(health.recheck, history.saveFile)
  const pathname = useNewPage()
  // Until the backend has answered, and for one from before V3, assume the older models.
  const emotions = health.health?.emotions ?? SIX_EMOTIONS
  return (
    <AppShell health={health} account={account} onLogOut={onLogOut}>
      <ErrorBoundary key={pathname}>
        <Routes>
          <Route path="/" element={<Home emotions={emotions} onConnectionProblem={health.recheck} />} />
          <Route path="/dashboard" element={<Dashboard history={history} />} />
          <Route path="/analyze" element={<Analyzer emotions={emotions} history={history} onConnectionProblem={health.recheck} />} />
          <Route path="/explain" element={<Explain onConnectionProblem={health.recheck} />} />
          <Route path="/batch" element={<Batch batch={batch} />} />
          <Route path="/history" element={<History history={history} />} />
          <Route path="/login" element={<Navigate to="/dashboard" replace />} />
          <Route path="/signup" element={<Navigate to="/dashboard" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </ErrorBoundary>
    </AppShell>
  )
}
