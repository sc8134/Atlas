import { NavLink } from 'react-router-dom'
import { useEffect, useRef, useState } from 'react'
import Logo from './Logo'
import { getModelDownloadStatus, type ModelDownloadStatus } from '../api/client'

const MINI_BAR_POLL_MS = 3000

interface SidebarProps {
  agentsCount: number
  storageUsedBytes: number
  storageTotalBytes: number
}

function formatStorageGB(bytes: number): string {
  return (bytes / 1_073_741_824).toFixed(1)
}

const NAV_ITEMS: {
  to: string
  label: string
  icon: (active: boolean) => React.ReactNode
}[] = [
  { to: '/downloads', label: 'Home', icon: (a) => <DashboardIcon active={a} /> },
  { to: '/media', label: 'Medias', icon: (a) => <MediaIcon active={a} /> },
  { to: '/search', label: 'Search Hub', icon: (a) => <SearchIcon active={a} /> },
  { to: '/file-downloads', label: 'File Downloads', icon: (a) => <FileDownloadIcon active={a} /> },
  { to: '/analytics', label: 'Analytics', icon: (a) => <AnalyticsIcon active={a} /> },
]

const SYS_NAV_ITEMS: {
  to: string
  label: string
  icon: (active: boolean) => React.ReactNode
  badge?: (count: number) => React.ReactNode
}[] = [
  {
    to: '/settings',
    label: 'Setting',
    icon: (a) => <SettingsIcon active={a} />,
  },
  {
    to: '/status',
    label: 'Status',
    icon: (a) => <StatusIcon active={a} />,
    badge: (count) => (
      <span
        style={{
          marginLeft: 'auto',
          fontSize: 9,
          fontWeight: 700,
          padding: '1px 6px',
          borderRadius: 20,
          backgroundColor: count > 0 ? '#10b981' : '#374151',
          color: '#ffffff',
        }}
        title={`${count} agents online`}
      >
        {count}
      </span>
    ),
  },
]

const SECTION_LABEL: React.CSSProperties = {
  color: '#4a4a6a',
  fontSize: '9px',
  letterSpacing: '2px',
  fontFamily: 'Inter, system-ui, sans-serif',
  fontWeight: 600,
  textTransform: 'uppercase',
}

export default function Sidebar({
  agentsCount,
  storageUsedBytes,
  storageTotalBytes,
}: SidebarProps) {
  const storagePercent =
    storageTotalBytes > 0
      ? Math.min(100, Math.round((storageUsedBytes / storageTotalBytes) * 100))
      : 0

  // ---- AI Model MiniBar state -------------------------------------------
  const [modelStatus, setModelStatus] = useState<ModelDownloadStatus | null>(null)
  const [showReady, setShowReady] = useState(false)
  const readyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    let cancelled = false

    function poll() {
      getModelDownloadStatus()
        .then((data) => {
          if (cancelled) return
          setModelStatus((prev) => {
            if (data.state === 'ready' && prev?.state === 'downloading') {
              // Transition to "ready" flash: show "AI Ready ✓" for 5 seconds.
              setShowReady(true)
              if (readyTimerRef.current) clearTimeout(readyTimerRef.current)
              readyTimerRef.current = setTimeout(() => {
                if (!cancelled) setShowReady(false)
              }, 5000)
            }
            return data
          })
        })
        .catch(() => {})
    }

    poll()
    const id = window.setInterval(poll, MINI_BAR_POLL_MS)
    return () => {
      cancelled = true
      window.clearInterval(id)
      if (readyTimerRef.current) clearTimeout(readyTimerRef.current)
    }
  }, [])

  const showMiniBar =
    modelStatus !== null &&
    (modelStatus.state === 'downloading' || showReady)
  // -----------------------------------------------------------------------

  return (
    <aside
      className="bg-shell-sidebar border-r border-shell-border"
      style={{
        width: 220,
        flexShrink: 0,
        height: '100vh',
        display: 'flex',
        flexDirection: 'column',
        position: 'fixed',
        left: 0,
        top: 0,
        zIndex: 40,
        overflowX: 'hidden',
      }}
    >
      {/* Logo block */}
      <div
        className="border-b border-shell-border"
        style={{
          height: 64,
          flexShrink: 0,
          display: 'flex',
          alignItems: 'center',
          gap: 10,
          padding: '0 16px',
        }}
      >
        <Logo size={32} />
        <div>
          <p
            style={{
              color: '#c4b5fd',
              fontFamily: 'Inter, system-ui, sans-serif',
              fontWeight: 800,
              fontSize: 14,
              letterSpacing: '0.15em',
              lineHeight: 1.2,
              margin: 0,
            }}
          >
            ATLAS AI
          </p>
          <p
            style={{
              color: '#4a4a6a',
              fontFamily: 'Inter, system-ui, sans-serif',
              fontWeight: 400,
              fontSize: 8,
              letterSpacing: '0.08em',
              margin: 0,
            }}
          >
            Universal AI Downloader
          </p>
        </div>
      </div>

      {/* Scrollable nav body */}
      <div
        style={{
          flex: 1,
          overflowY: 'auto',
          overflowX: 'hidden',
          scrollbarWidth: 'none',
          padding: '12px 8px 0',
          display: 'flex',
          flexDirection: 'column',
          gap: 2,
        }}
      >
        {/* Section label */}
        <p style={{ ...SECTION_LABEL, padding: '0 8px', marginBottom: 4 }}>Navigation</p>

        {/* Primary nav */}
        <nav style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {NAV_ITEMS.map(({ to, label, icon }) => (
            <NavLink
              key={label}
              to={to}
              style={({ isActive }) => ({
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                padding: '8px 10px',
                borderRadius: 8,
                fontSize: 13,
                fontFamily: 'Inter, system-ui, sans-serif',
                fontWeight: isActive ? 600 : 400,
                color: isActive ? '#c4b5fd' : '#6d6d8a',
                /* active bg: purple-pill token (rgba(124,58,237,0.2)) */
                backgroundColor: isActive ? 'rgba(124,58,237,0.2)' : 'transparent',
                textDecoration: 'none',
                transition: 'all 0.15s',
              })}
              onMouseEnter={(e) => {
                const el = e.currentTarget
                if (el.getAttribute('aria-current') !== 'page') {
                  /* hover bg: purple-muted token (rgba(124,58,237,0.15)) shifted lighter */
                  el.style.backgroundColor = 'rgba(124,58,237,0.08)'
                  el.style.color = '#a5b4fc'
                }
              }}
              onMouseLeave={(e) => {
                const el = e.currentTarget
                if (el.getAttribute('aria-current') !== 'page') {
                  el.style.backgroundColor = 'transparent'
                  el.style.color = '#6d6d8a'
                }
              }}
            >
              {({ isActive }) => (
                <>
                  {icon(isActive)}
                  <span>{label}</span>
                  {isActive && (
                    <span
                      style={{
                        marginLeft: 'auto',
                        width: 4,
                        height: 4,
                        borderRadius: '50%',
                        backgroundColor: '#8b5cf6',
                        flexShrink: 0,
                      }}
                    />
                  )}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        {/* Divider */}
        <div className="bg-shell-border" style={{ height: 1, margin: '10px 4px' }} />

        {/* System section */}
        <p style={{ ...SECTION_LABEL, padding: '0 8px', marginBottom: 4 }}>System</p>
        <nav style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {SYS_NAV_ITEMS.map(({ to, label, icon, badge }) => (
            <NavLink
              key={label}
              to={to}
              style={({ isActive }) => ({
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                padding: '8px 10px',
                borderRadius: 8,
                fontSize: 13,
                fontFamily: 'Inter, system-ui, sans-serif',
                fontWeight: isActive ? 600 : 400,
                color: isActive ? '#c4b5fd' : '#6d6d8a',
                /* active bg: purple-pill token */
                backgroundColor: isActive ? 'rgba(124,58,237,0.2)' : 'transparent',
                textDecoration: 'none',
                transition: 'all 0.15s',
              })}
              onMouseEnter={(e) => {
                const el = e.currentTarget
                if (el.getAttribute('aria-current') !== 'page') {
                  el.style.backgroundColor = 'rgba(124,58,237,0.08)'
                  el.style.color = '#a5b4fc'
                }
              }}
              onMouseLeave={(e) => {
                const el = e.currentTarget
                if (el.getAttribute('aria-current') !== 'page') {
                  el.style.backgroundColor = 'transparent'
                  el.style.color = '#6d6d8a'
                }
              }}
            >
              {({ isActive }) => (
                <>
                  {icon(isActive)}
                  <span>{label}</span>
                  {badge?.(agentsCount)}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        <div style={{ flex: 1 }} />
      </div>

      {/* AI Model MiniBar — only visible while downloading or just-ready */}
      {showMiniBar && (
        <div style={{ padding: '0 12px 10px', flexShrink: 0 }}>
          <div
            className="bg-shell-surface border border-shell-border"
            style={{
              borderRadius: 10,
              padding: '10px 12px',
            }}
          >
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                marginBottom: showReady ? 0 : 6,
              }}
            >
              {showReady ? (
                <span
                  style={{
                    color: '#34d399',
                    fontSize: 11,
                    fontFamily: 'Inter, system-ui, sans-serif',
                    fontWeight: 600,
                  }}
                >
                  AI Ready ✓
                </span>
              ) : (
                <>
                  <span
                    style={{
                      color: '#6d6d8a',
                      fontSize: 9,
                      fontFamily: 'Inter, system-ui, sans-serif',
                      fontWeight: 600,
                      letterSpacing: '1.5px',
                      textTransform: 'uppercase',
                    }}
                  >
                    AI Model
                  </span>
                  <span
                    style={{
                      color: '#8b5cf6',
                      fontSize: 9,
                      fontFamily: '"JetBrains Mono", monospace',
                      fontWeight: 700,
                    }}
                  >
                    {(modelStatus?.progress_pct ?? 0).toFixed(0)}%
                  </span>
                </>
              )}
            </div>
            {!showReady && (
              <div
                style={{
                  height: 4,
                  borderRadius: 2,
                  backgroundColor: '#1e1b4b',
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    height: '100%',
                    borderRadius: 2,
                    width: `${modelStatus?.progress_pct ?? 0}%`,
                    background: 'linear-gradient(90deg, #7c3aed, #8b5cf6)',
                    transition: 'width 0.5s ease',
                  }}
                />
              </div>
            )}
          </div>
        </div>
      )}

      {/* Download Quota badge */}
      <div style={{ padding: '12px 12px 0', flexShrink: 0 }}>
        <div
          className="bg-shell-surface border border-shell-border"
          style={{
            borderRadius: 10,
            padding: '10px 12px',
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: 6,
            }}
          >
            <span
              style={{
                color: '#6d6d8a',
                fontSize: 9,
                fontFamily: 'Inter, system-ui, sans-serif',
                fontWeight: 600,
                letterSpacing: '1.5px',
                textTransform: 'uppercase',
              }}
            >
              Download Quota
            </span>
            <span
              style={{
                color: '#8b5cf6',
                fontSize: 9,
                fontFamily: '"JetBrains Mono", monospace',
                fontWeight: 700,
              }}
            >
              {storageTotalBytes > 0 ? `${formatStorageGB(storageUsedBytes)} / ${formatStorageGB(storageTotalBytes)} GB` : 'Unlimited'}
            </span>
          </div>

          {/* Progress bar */}
          <div
            style={{
              height: 4,
              borderRadius: 2,
              backgroundColor: '#1e1b4b',
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                height: '100%',
                borderRadius: 2,
                width: `${storagePercent}%`,
                background: 'linear-gradient(90deg, #7c3aed, #8b5cf6)',
                transition: 'width 0.5s ease',
              }}
            />
          </div>
        </div>
      </div>

      {/* Bottom spacer */}
      <div style={{ height: 16 }} />
    </aside>
  )
}

/* ── Icons ── */

function DashboardIcon({ active }: { active: boolean }) {
  const c = active ? '#8b5cf6' : '#4a4a6a'
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
      <rect x="1" y="1" width="6" height="6" rx="1.5" stroke={c} strokeWidth="1.5" />
      <rect x="9" y="1" width="6" height="6" rx="1.5" stroke={c} strokeWidth="1.5" />
      <rect x="1" y="9" width="6" height="6" rx="1.5" stroke={c} strokeWidth="1.5" />
      <rect x="9" y="9" width="6" height="6" rx="1.5" stroke={c} strokeWidth="1.5" />
    </svg>
  )
}

function MediaIcon({ active }: { active: boolean }) {
  const c = active ? '#8b5cf6' : '#4a4a6a'
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
      <rect x="1" y="2" width="14" height="10" rx="1.5" stroke={c} strokeWidth="1.5" />
      <path d="M6 5.5l5 2.5-5 2.5V5.5z" fill={c} />
    </svg>
  )
}

function SearchIcon({ active }: { active: boolean }) {
  const c = active ? '#8b5cf6' : '#4a4a6a'
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
      <circle cx="7" cy="7" r="4.5" stroke={c} strokeWidth="1.5" />
      <path d="M10.5 10.5l3 3" stroke={c} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

function AnalyticsIcon({ active }: { active: boolean }) {
  const c = active ? '#8b5cf6' : '#4a4a6a'
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
      <path d="M2 12l3-4 3 2 3-5 3 3" stroke={c} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M2 14h12" stroke={c} strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  )
}

function SettingsIcon({ active }: { active: boolean }) {
  const c = active ? '#8b5cf6' : '#4a4a6a'
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
      <circle cx="8" cy="8" r="2.5" stroke={c} strokeWidth="1.5" />
      <path
        d="M8 1v2M8 13v2M1 8h2M13 8h2M2.93 2.93l1.41 1.41M11.66 11.66l1.41 1.41M2.93 13.07l1.41-1.41M11.66 4.34l1.41-1.41"
        stroke={c}
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}

function StatusIcon({ active }: { active: boolean }) {
  const c = active ? '#8b5cf6' : '#4a4a6a'
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
      <circle cx="8" cy="8" r="6" stroke={c} strokeWidth="1.5" />
      <path
        d="M5 8h2l1.5-2.5L10 10l1.5-2H13"
        stroke={c}
        strokeWidth="1.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function FileDownloadIcon({ active }: { active: boolean }) {
  const c = active ? '#8b5cf6' : '#4a4a6a'
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
      <path d="M3 12h10" stroke={c} strokeWidth="1.5" strokeLinecap="round" />
      <path d="M8 3v7M5 7l3 3 3-3" stroke={c} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
