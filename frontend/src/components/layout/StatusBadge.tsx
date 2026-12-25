import type { HealthState } from '../../hooks/useHealth'

const VIEW = {
  checking: { dot: 'bg-muted', label: 'Checking backend…' },
  waking: { dot: 'bg-caution', label: 'Backend waking up…' },
  ok: { dot: 'bg-good', label: 'Model ready' },
  unavailable: { dot: 'bg-caution', label: 'Model not loaded' },
  offline: { dot: 'bg-danger', label: 'Backend offline' },
  no_backend: { dot: 'bg-muted', label: 'Demo without a backend' },
} as const

export function StatusBadge({ state, health, recheck }: HealthState & { recheck: () => void }) {
  const { dot, label } = VIEW[state]
  const detail = state === 'ok' && health?.features ? `${health.model} · ${health.features.toLocaleString('en')} features` : null
  return (
    <div className="rounded-xl border border-line bg-panel/60 px-3.5 py-3 text-sm">
      <div className="flex items-center gap-2.5" role="status">
        <span className={`size-2 shrink-0 rounded-full ${dot}`} aria-hidden />
        <span className="font-medium">{label}</span>
      </div>
      {detail && <p className="mt-1 pl-4.5 text-xs text-muted">{detail}</p>}
      {(state === 'offline' || state === 'unavailable') && (
        <button type="button" onClick={recheck} className="mt-1 ml-4.5 min-h-6 text-xs font-medium text-soft underline underline-offset-2 hover:text-ink">
          Check again
        </button>
      )}
    </div>
  )
}
