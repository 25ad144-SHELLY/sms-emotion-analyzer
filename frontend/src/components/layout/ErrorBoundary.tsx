import { Component, type ReactNode } from 'react'
import { Button } from '../ui/Button'

/** Keeps the menu usable if a page crashes or part of it can't be downloaded. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div role="alert" className="rounded-2xl border border-danger/35 bg-danger/8 p-6">
        <h1 className="font-semibold">This page stopped working</h1>
        <p className="mt-1 text-sm text-soft">Reload to try again. Your saved history is not affected.</p>
        <Button className="mt-5" onClick={() => window.location.reload()}>Reload</Button>
      </div>
    )
  }
}
