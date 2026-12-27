import { useHealth } from '../src/hooks/useHealth'
import { SignedInApp } from '../src/SignedInApp'
import { ana } from './fixtures'

/** The app for someone who is already logged in. The tests in auth.test.tsx start the real one, with its login. */
export function App() {
  return <SignedInApp account={ana} health={useHealth()} onLogOut={async () => {}} />
}
