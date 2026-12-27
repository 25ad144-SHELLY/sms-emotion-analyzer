import { AudioWaveform, FileSpreadsheet, History, House, LayoutDashboard, type LucideIcon, MessageSquareText, Network } from 'lucide-react'
import { NavLink } from 'react-router'
import type { Account } from '../../api/types'
import type { HealthState } from '../../hooks/useHealth'
import { AccountBox } from './AccountBox'
import { StatusBadge } from './StatusBadge'

const ITEMS: { label: string; icon: LucideIcon; to: string }[] = [
  { label: 'Home', icon: House, to: '/' },
  { label: 'Analyzer', icon: MessageSquareText, to: '/analyze' },
  { label: 'Explain', icon: Network, to: '/explain' },
  { label: 'Batch', icon: FileSpreadsheet, to: '/batch' },
  { label: 'Dashboard', icon: LayoutDashboard, to: '/dashboard' },
  { label: 'History', icon: History, to: '/history' },
]
const ROW = 'flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium'

export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <span className="grid size-8 place-items-center rounded-[10px] bg-accent">
        <AudioWaveform className="size-4.5 text-white" strokeWidth={2.4} aria-hidden />
      </span>
      <span className="text-[15px] font-semibold tracking-[0.14em]">EMOTIS</span>
    </span>
  )
}

interface Props {
  health: HealthState & { recheck: () => void }
  account: Account
  onLogOut: () => Promise<void>
  onNavigate: () => void
}

export function Sidebar({ health, account, onLogOut, onNavigate }: Props) {
  return (
    <div className="flex h-full flex-col overflow-y-auto px-4 py-6">
      <div className="px-2"><Logo /></div>
      <nav aria-label="Main" className="mt-9">
        <ul className="space-y-1">
          {ITEMS.map(({ label, icon: Icon, to }) => (
            <li key={label}>
              <NavLink
                to={to} end
                onClick={onNavigate}
                className={({ isActive }) =>
                  `${ROW} transition-colors ${isActive ? 'bg-raised text-ink [&_svg]:text-accent' : 'text-soft hover:bg-panel hover:text-ink'}`}
              >
                <Icon className="size-4.5" aria-hidden /> {label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="mt-auto space-y-3 pt-6">
        <AccountBox account={account} onLogOut={onLogOut} />
        <StatusBadge {...health} />
      </div>
    </div>
  )
}
