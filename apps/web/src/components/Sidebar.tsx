import { NavLink } from 'react-router-dom'
import Logo from './Logo'

interface EngineInfo {
  name: string
  available: boolean
}

interface SidebarProps {
  engines: EngineInfo[]
  storageUsedBytes: number
  storageTotalBytes: number
  bandwidthBytesPerSec: number
  onOpenChat?: () => void
}

const NAV_ITEMS = [
  { to: 'downloads', label: 'Downloads', icon: DownloadIcon },
  { to: 'status', label: 'Status', icon: StatusIcon },
  { to: 'settings', label: 'Settings', icon: SettingsIcon },
]

function formatSpeed(bps: number): string {
  if (bps >= 1_000_000) return (bps / 1_000_000).toFixed(1)
  if (bps >= 1_000) return (bps / 1_000).toFixed(1)
  return bps.toFixed(0)
}

function speedUnit(bps: number): string {
  if (bps >= 1_000_000) return 'MB/s'
  if (bps >= 1_000) return 'KB/s'
  return 'B/s'
}

function formatStorageGB(bytes: number): string {
  return (bytes / 1_073_741_824).toFixed(1)
}

export default function Sidebar({ engines, storageUsedBytes, storageTotalBytes, bandwidthBytesPerSec, onOpenChat }: SidebarProps) {
  const storagePercent = storageTotalBytes > 0
    ? Math.min(100, Math.round((storageUsedBytes / storageTotalBytes) * 100))
    : 0

  return (
    <aside
      className="flex flex-col h-screen fixed left-0 top-0 w-[200px] border-r overflow-hidden"
      style={{ backgroundColor: '#070d1a', borderColor: '#1e3a5f' }}
    >
      {/* Logo area */}
      <div className="flex items-center gap-2 px-3 h-16 shrink-0 border-b" style={{ borderColor: '#1e3a5f' }}>
        <Logo size={32} />
        <div className="min-w-0">
          <p
            className="font-bold tracking-widest text-sm leading-tight"
            style={{ color: '#f1f5f9', fontFamily: '"Space Grotesk", sans-serif', letterSpacing: '0.15em' }}
          >
            ATLAS
          </p>
          <p className="text-[9px] tracking-widest leading-tight" style={{ color: '#475569' }}>
            AI PLATFORM
          </p>
        </div>
      </div>

      {/* Navigation */}
      <nav className="mt-2 px-2 space-y-0.5">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              isActive
                ? 'flex items-center gap-2.5 px-3 py-2 rounded text-sm font-medium border-l-[3px] transition-colors'
                : 'flex items-center gap-2.5 px-3 py-2 rounded text-sm font-medium border-l-[3px] transition-colors'
            }
            style={({ isActive }) =>
              isActive
                ? {
                    backgroundColor: 'rgba(245, 158, 11, 0.08)',
                    borderLeftColor: '#f59e0b',
                    color: '#f59e0b',
                  }
                : {
                    backgroundColor: 'transparent',
                    borderLeftColor: 'transparent',
                    color: '#94a3b8',
                  }
            }
          >
            {({ isActive }) => (
              <>
                <Icon active={isActive} />
                {label}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Divider */}
      <div className="mx-3 my-3 h-px" style={{ backgroundColor: '#1e3a5f' }} />

      {/* AI Chat button */}
      <div className="px-2">
        <button
          onClick={onOpenChat}
          className="flex items-center gap-2.5 px-3 py-2 rounded text-sm font-medium border-l-[3px] transition-colors w-full text-left"
          style={{ backgroundColor: 'transparent', borderLeftColor: 'transparent', color: '#94a3b8' }}
          onMouseEnter={(e) => {
            const el = e.currentTarget as HTMLButtonElement
            el.style.backgroundColor = 'rgba(245, 158, 11, 0.06)'
            el.style.color = '#f1f5f9'
          }}
          onMouseLeave={(e) => {
            const el = e.currentTarget as HTMLButtonElement
            el.style.backgroundColor = 'transparent'
            el.style.color = '#94a3b8'
          }}
          aria-label="Open AI Chat"
        >
          <ChatBubbleIcon />
          AI Chat
        </button>
      </div>

      {/* Divider */}
      <div className="mx-3 my-3 h-px" style={{ backgroundColor: '#1e3a5f' }} />
      <div className="px-3 space-y-2">
        <p className="text-[9px] font-semibold tracking-widest" style={{ color: '#475569' }}>
          ENGINES
        </p>
        <div className="space-y-1.5">
          {engines.length === 0 ? (
            <p className="text-xs" style={{ color: '#334155' }}>None detected</p>
          ) : (
            engines.map((eng) => (
              <div
                key={eng.name}
                className="flex items-center gap-2 px-2 py-1 rounded text-xs"
                style={{ backgroundColor: '#0d1f3c' }}
                title={!eng.available ? `${eng.name} is not installed` : eng.name}
              >
                <span
                  className="w-1.5 h-1.5 rounded-full shrink-0"
                  style={{ backgroundColor: eng.available ? '#10b981' : '#f59e0b' }}
                />
                <span style={{ color: '#94a3b8' }}>{eng.name}</span>
                {!eng.available && (
                  <span className="ml-auto text-[8px]" style={{ color: '#f59e0b' }}>!</span>
                )}
              </div>
            ))
          )}
        </div>
      </div>

      {/* Divider */}
      <div className="mx-3 my-3 h-px" style={{ backgroundColor: '#1e3a5f' }} />

      {/* Storage meter */}
      <div className="px-3 space-y-1.5">
        <p className="text-[9px] font-semibold tracking-widest" style={{ color: '#475569' }}>
          STORAGE
        </p>
        <div className="w-full h-1.5 rounded-full overflow-hidden" style={{ backgroundColor: '#1e3a5f' }}>
          <div
            className="h-full rounded-full transition-all duration-500"
            style={{ width: `${storagePercent}%`, backgroundColor: '#f59e0b' }}
          />
        </div>
        <p className="text-[10px]" style={{ color: '#475569', fontFamily: '"JetBrains Mono", monospace' }}>
          {formatStorageGB(storageUsedBytes)} / {formatStorageGB(storageTotalBytes)} GB
        </p>
      </div>

      {/* Bandwidth display */}
      <div className="px-3 mt-3 space-y-0.5">
        <p className="text-[9px] font-semibold tracking-widest" style={{ color: '#475569' }}>
          BANDWIDTH
        </p>
        <div className="flex items-baseline gap-1">
          <span
            className="text-xl font-bold leading-none"
            style={{ color: '#06b6d4', fontFamily: '"JetBrains Mono", monospace' }}
          >
            {formatSpeed(bandwidthBytesPerSec)}
          </span>
          <span className="text-[10px]" style={{ color: '#475569' }}>
            {speedUnit(bandwidthBytesPerSec)}
          </span>
        </div>
      </div>

      {/* Spacer */}
      <div className="flex-1" />

      {/* User avatar / footer */}
      <div className="px-3 py-3 border-t" style={{ borderColor: '#1e3a5f' }}>
        <div className="flex items-center gap-2">
          <div
            className="w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0"
            style={{ backgroundColor: '#0d1f3c', color: '#06b6d4', border: '1px solid #1e3a5f' }}
          >
            U
          </div>
          <div className="min-w-0">
            <p className="text-xs font-medium truncate" style={{ color: '#f1f5f9' }}>User</p>
            <p className="text-[9px] truncate" style={{ color: '#475569' }}>Atlas v0.1.0</p>
          </div>
        </div>
      </div>
    </aside>
  )
}

function DownloadIcon({ active }: { active: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path
        d="M8 1v9M4 7l4 4 4-4M2 13h12"
        stroke={active ? '#f59e0b' : '#475569'}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function StatusIcon({ active }: { active: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <circle
        cx="8" cy="8" r="6"
        stroke={active ? '#f59e0b' : '#475569'}
        strokeWidth="1.5"
      />
      <path
        d="M5 8h2l1.5-2.5L10 10l1.5-2H13"
        stroke={active ? '#f59e0b' : '#475569'}
        strokeWidth="1.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function SettingsIcon({ active }: { active: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <circle
        cx="8" cy="8" r="2.5"
        stroke={active ? '#f59e0b' : '#475569'}
        strokeWidth="1.5"
      />
      <path
        d="M8 1v2M8 13v2M1 8h2M13 8h2M2.93 2.93l1.41 1.41M11.66 11.66l1.41 1.41M2.93 13.07l1.41-1.41M11.66 4.34l1.41-1.41"
        stroke={active ? '#f59e0b' : '#475569'}
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}

function ChatBubbleIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path
        d="M2 3a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H9l-3 2v-2H3a1 1 0 0 1-1-1V3Z"
        stroke="#94a3b8"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
