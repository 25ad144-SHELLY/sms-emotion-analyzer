import { useEffect, useRef } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router'
import { AppShell } from './components/layout/AppShell'
import { ErrorBoundary } from './components/layout/ErrorBoundary'
import { focusPageTitle } from './components/layout/PageHeader'
import { useBatch } from './hooks/useBatch'
import { useHealth } from './hooks/useHealth'
import { Analyzer } from './pages/Analyzer'
import { Batch } from './pages/Batch'
import { Dashboard } from './pages/Dashboard'
import { Explain } from './pages/Explain'
import { History } from './pages/History'
import { Home } from './pages/Home'

export function App() {
  const health = useHealth()
  // Kept here so that a batch keeps running, and its results stay, while other pages are open.
  const batch = useBatch(health.recheck)
  const { pathname } = useLocation()
  const shown = useRef(pathname)
  useEffect(() => {
    if (shown.current === pathname) return
    shown.current = pathname
    window.scrollTo(0, 0)
    // After the phone menu has given focus back to its button.
    requestAnimationFrame(focusPageTitle)
  }, [pathname])
  return (
    <AppShell health={health}>
      <ErrorBoundary key={pathname}>
        <Routes>
          <Route path="/" element={<Home onConnectionProblem={health.recheck} />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/analyze" element={<Analyzer onConnectionProblem={health.recheck} />} />
          <Route path="/explain" element={<Explain onConnectionProblem={health.recheck} />} />
          <Route path="/batch" element={<Batch batch={batch} />} />
          <Route path="/history" element={<History />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </ErrorBoundary>
    </AppShell>
  )
}
