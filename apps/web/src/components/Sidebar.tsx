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

const WORKSPACE_NAV: { to: string; label: string; icon: (a: boolean) => React.ReactNode }[] = [
  { to: '/downloads', label: 'Downloads', icon: (a) => <DownloadIcon active={a} /> },
  { to: '/media', label: 'Media Library', icon: (a) => <MediaIcon active={a} /> },
  { to: '/analytics', label: 'Analytics', icon: (a) => <AnalyticsIcon active={a} /> },
  { to: '/search', label: 'Search', icon: (a) => <SearchNavIcon active={a} /> },
]

const SYSTEM_NAV: { label: string; icon: (a: boolean) => React.ReactNode; badge?: string }[] = [
  { label: 'Status', icon: (a) => <StatusIcon active={a} />, badge: '6' },
  { label: 'Settings', icon: (a) => <SettingsIcon active={a} /> },
]

const STATIC_ENGINES: { name: string; color: string }[] = [
  { name: 'yt-dlp', color: '#10b981' },
  { name: 'aria2', color: '#10b981' },
  { name: 'ffmpeg', color: '#f59e0b' },
  { name: 'my-dl', color: '#475569' },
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

const SECTION_LABEL_STYLE: React.CSSProperties = {
  color: '#475569',
  fontSize: '9px',
  letterSpacing: '2.5px',
  fontFamily: 'Inter, system-ui, sans-serif',
  fontWeight: 600,
  textTransform: 'uppercase',
}

export default function Sidebar({
  engines,
  storageUsedBytes,
  storageTotalBytes,
  bandwidthBytesPerSec,
  onOpenChat,
}: SidebarProps) {
  const storagePercent =
    storageTotalBytes > 0
      ? Math.min(100, Math.round((storageUsedBytes / storageTotalBytes) * 100))
      : 0

  /* Merge live engine data with the static list for availability dots */
  const engineMap = new Map(engines.map((e) => [e.name, e.available]))
  const displayEngines = STATIC_ENGINES.map((e) => ({
    ...e,
    color:
      engineMap.has(e.name)
        ? engineMap.get(e.name)
          ? e.name === 'ffmpeg'
            ? '#f59e0b'
            : '#10b981'
          : '#475569'
        : e.color,
  }))

  return (
    <aside
      className="flex flex-col h-screen fixed left-0 top-0 overflow-hidden"
      style={{
        width: 280,
        backgroundColor: '#000000',
        borderRight: '1px solid transparent',
        borderImage:
          'linear-gradient(180deg, rgba(200,150,12,0.2) 0%, rgba(245,208,96,0.9) 50%, rgba(200,150,12,0.2) 100%) 1',
      }}
    >
      {/* 1. Logo block */}
      <div
        className="flex items-center gap-3 px-5 shrink-0"
        style={{
          height: 76,
          borderBottom: '1px solid',
          borderImage:
            'radial-gradient(ellipse at 50% 100%, rgba(200,150,12,0.6) 0%, transparent 70%) 1',
        }}
      >
        <Logo size={36} />
        <div className="min-w-0 flex-1">
          <p
            style={{
              color: '#f59e0b',
              fontFamily: 'Inter, system-ui, sans-serif',
              fontWeight: 800,
              fontSize: 16,
              letterSpacing: '0.18em',
              lineHeight: 1.2,
            }}
          >
            ATLAS
          </p>
          <p style={{ ...SECTION_LABEL_STYLE, letterSpacing: '1.5px', fontSize: 8 }}>
            AI PLATFORM
          </p>
        </div>
      </div>

      {/* Scrollable body */}
      <div className="flex-1 overflow-y-auto overflow-x-hidden" style={{ scrollbarWidth: 'none' }}>
        {/* 2. WORKSPACE section */}
        <div className="px-4 pt-4 pb-1">
          <p style={SECTION_LABEL_STYLE}>WORKSPACE</p>
        </div>

        {/* 3. Workspace nav */}
        <nav className="px-2 space-y-0.5 mt-1">
          {WORKSPACE_NAV.map(({ to, label, icon }) => (
            <NavLink
              key={label}
              to={to}
              className={() => 'flex items-center gap-2.5 px-3 py-2 rounded text-sm font-medium border-l-[3px] transition-colors'}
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
                  {icon(isActive)}
                  <span style={{ fontFamily: 'Inter, system-ui, sans-serif', fontWeight: isActive ? 600 : 400 }}>
                    {label}
                  </span>
                </>
              )}
            </NavLink>
          ))}

          {/* AI Chat as nav button */}
          <button
            onClick={onOpenChat}
            className="flex items-center gap-2.5 px-3 py-2 rounded text-sm font-medium border-l-[3px] transition-colors w-full text-left"
            style={{ backgroundColor: 'transparent', borderLeftColor: 'transparent', color: '#94a3b8' }}
            onMouseEnter={(e) => {
              e.currentTarget.style.backgroundColor = 'rgba(245,158,11,0.06)'
              e.currentTarget.style.color = '#f59e0b'
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.backgroundColor = 'transparent'
              e.currentTarget.style.color = '#94a3b8'
            }}
            aria-label="Open AI Chat"
          >
            <ChatBubbleIcon />
            <span style={{ fontFamily: 'Inter, system-ui, sans-serif' }}>AI Chat</span>
          </button>

          <button
            className="flex items-center gap-2.5 px-3 py-2 rounded text-sm font-medium border-l-[3px] w-full text-left"
            style={{ backgroundColor: 'transparent', borderLeftColor: 'transparent', color: '#94a3b8' }}
            onMouseEnter={(e) => {
              e.currentTarget.style.backgroundColor = 'rgba(245,158,11,0.06)'
              e.currentTarget.style.color = '#f59e0b'
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.backgroundColor = 'transparent'
              e.currentTarget.style.color = '#94a3b8'
            }}
          >
            <SearchIcon />
            <span style={{ fontFamily: 'Inter, system-ui, sans-serif' }}>Search</span>
          </button>
        </nav>

        {/* 4. Divider */}
        <div className="mx-4 my-3 h-px" style={{ backgroundColor: '#1e293b' }} />

        {/* 5. SYSTEM section */}
        <div className="px-4 pb-1">
          <p style={SECTION_LABEL_STYLE}>SYSTEM</p>
        </div>
        <nav className="px-2 space-y-0.5 mt-1">
          {SYSTEM_NAV.map(({ label, icon, badge }) => {
            const to = label === 'Settings' ? '/settings' : '/status'
            return (
              <NavLink
                key={label}
                to={to}
                className={() =>
                  'flex items-center gap-2.5 px-3 py-2 rounded text-sm font-medium border-l-[3px] transition-colors'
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
                    {icon(isActive)}
                    <span style={{ fontFamily: 'Inter, system-ui, sans-serif', fontWeight: isActive ? 600 : 400 }}>
                      {label}
                    </span>
                    {badge && (
                      <span
                        className="ml-auto text-[9px] font-bold px-1.5 py-0.5 rounded-full"
                        style={{ backgroundColor: '#10b981', color: '#ffffff' }}
                      >
                        {badge}
                      </span>
                    )}
                  </>
                )}
              </NavLink>
            )
          })}
        </nav>

        {/* 7. Divider */}
        <div className="mx-4 my-3 h-px" style={{ backgroundColor: '#1e293b' }} />

        {/* 8. ENGINES section */}
        <div className="px-4 pb-1">
          <p style={SECTION_LABEL_STYLE}>ENGINES</p>
        </div>
        <div className="px-3 mt-1 space-y-1.5">
          {displayEngines.map((eng) => (
            <div
              key={eng.name}
              className="flex items-center gap-2 px-2.5 py-1.5 rounded-full"
              style={{ backgroundColor: '#0d0d0d', border: '1px solid #1e293b' }}
            >
              <span
                className="w-1.5 h-1.5 rounded-full shrink-0"
                style={{ backgroundColor: eng.color }}
              />
              <span
                style={{
                  color: '#94a3b8',
                  fontSize: 11,
                  fontFamily: 'Inter, system-ui, sans-serif',
                }}
              >
                {eng.name}
              </span>
            </div>
          ))}
        </div>

        {/* 10. Divider */}
        <div className="mx-4 my-3 h-px" style={{ backgroundColor: '#1e293b' }} />

        {/* 11. STORAGE section */}
        <div className="px-4 pb-1">
          <p style={SECTION_LABEL_STYLE}>STORAGE</p>
        </div>
        <div className="px-3 mt-1 space-y-1.5">
          <div
            className="w-full h-1.5 rounded-full overflow-hidden"
            style={{ backgroundColor: '#1e293b' }}
          >
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{ width: `${storagePercent}%`, backgroundColor: 'rgba(245, 158, 11, 0.7)' }}
            />
          </div>
          <p
            style={{
              color: '#94a3b8',
              fontSize: 10,
              fontFamily: '"JetBrains Mono", monospace',
            }}
          >
            {formatStorageGB(storageUsedBytes)} / {formatStorageGB(storageTotalBytes)} GB
          </p>
        </div>

        {/* 12. LIVE SPEED section */}
        <div className="px-4 mt-3 pb-1">
          <p style={SECTION_LABEL_STYLE}>LIVE SPEED</p>
        </div>
        <div className="px-3 mt-1 flex items-end gap-2">
          <span
            style={{
              color: '#06b6d4',
              fontFamily: '"JetBrains Mono", monospace',
              fontWeight: 700,
              fontSize: 20,
              lineHeight: 1,
            }}
          >
            {formatSpeed(bandwidthBytesPerSec)}
          </span>
          <span style={{ color: '#475569', fontSize: 10, marginBottom: 2 }}>
            {speedUnit(bandwidthBytesPerSec)}
          </span>
          {/* Sparkline bars */}
          <div className="ml-auto flex items-end gap-0.5" style={{ height: 16 }}>
            {[0.3, 0.6, 0.4, 0.8, 0.5, 1.0, 0.7].map((h, i) => (
              <div
                key={i}
                style={{
                  width: 3,
                  height: `${h * 16}px`,
                  backgroundColor: '#06b6d4',
                  borderRadius: 1,
                  opacity: 0.7,
                  animation: `sparkle 1.5s ${i * 0.15}s ease-in-out infinite`,
                }}
              />
            ))}
          </div>
        </div>

        {/* 13. Phase badge */}
        <div className="px-3 mt-3">
          <div
            className="rounded-lg px-3 py-2"
            style={{ backgroundColor: '#0d0d0d', border: '1px solid #1e293b' }}
          >
            <p
              style={{
                color: '#475569',
                fontSize: 9,
                letterSpacing: '1.5px',
                fontFamily: 'Inter, system-ui, sans-serif',
                fontWeight: 600,
                textTransform: 'uppercase',
              }}
            >
              CURRENT BUILD
            </p>
            <p
              style={{
                color: '#f59e0b',
                fontSize: 11,
                fontFamily: 'Inter, system-ui, sans-serif',
                fontWeight: 600,
                marginTop: 2,
              }}
            >
              Phase 5 Atlas 1.0
            </p>
          </div>
        </div>

        <div className="h-4" />
      </div>

      {/* 14. Bottom divider */}
      <div className="mx-0 h-px" style={{ backgroundColor: '#1e293b' }} />

      {/* 14. User block */}
      <div className="px-4 py-3 shrink-0" style={{ height: 60 }}>
        <div className="flex items-center gap-2.5">
          <div
            className="w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold shrink-0"
            style={{
              backgroundColor: '#1e293b',
              color: '#f59e0b',
              border: '1px solid #334155',
            }}
          >
            SC
          </div>
          <div className="min-w-0 flex-1">
            <p
              style={{
                color: '#f1f5f9',
                fontSize: 12,
                fontFamily: 'Inter, system-ui, sans-serif',
                fontWeight: 500,
              }}
            >
              Sagar
            </p>
            <p style={{ color: '#475569', fontSize: 9, fontFamily: 'Inter, system-ui, sans-serif' }}>
              Atlas AI
            </p>
          </div>
          <span
            style={{
              color: '#f59e0b',
              fontSize: 9,
              fontFamily: 'Inter, system-ui, sans-serif',
              letterSpacing: '1px',
            }}
          >
            P5
          </span>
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

function MediaIcon({ active }: { active: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <rect x="1" y="2" width="14" height="10" rx="1.5" stroke={active ? '#f59e0b' : '#475569'} strokeWidth="1.5" />
      <path d="M6 5.5l5 2.5-5 2.5V5.5z" fill={active ? '#f59e0b' : '#475569'} />
    </svg>
  )
}

function AnalyticsIcon({ active }: { active: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path
        d="M2 12l3-4 3 2 3-5 3 3"
        stroke={active ? '#f59e0b' : '#475569'}
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M2 14h12" stroke={active ? '#f59e0b' : '#475569'} strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  )
}

function StatusIcon({ active }: { active: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <circle cx="8" cy="8" r="6" stroke={active ? '#f59e0b' : '#475569'} strokeWidth="1.5" />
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
      <circle cx="8" cy="8" r="2.5" stroke={active ? '#f59e0b' : '#475569'} strokeWidth="1.5" />
      <path
        d="M8 1v2M8 13v2M1 8h2M13 8h2M2.93 2.93l1.41 1.41M11.66 11.66l1.41 1.41M2.93 13.07l1.41-1.41M11.66 4.34l1.41-1.41"
        stroke={active ? '#f59e0b' : '#475569'}
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}

function SearchNavIcon({ active }: { active: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <circle cx="7" cy="7" r="4.5" stroke={active ? '#f59e0b' : '#475569'} strokeWidth="1.5" />
      <path d="M10.5 10.5l3 3" stroke={active ? '#f59e0b' : '#475569'} strokeWidth="1.5" strokeLinecap="round" />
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

function SearchIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
      <circle cx="7" cy="7" r="4.5" stroke="#475569" strokeWidth="1.5" />
      <path d="M10.5 10.5l3 3" stroke="#475569" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}
