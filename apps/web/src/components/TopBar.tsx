import { FormEvent, useState } from 'react'

interface TopBarProps {
  title: string
  subtitle: string
  onNewDownload: () => void
  searchQuery: string
  onSearchChange: (q: string) => void
}

export default function TopBar({
  title,
  subtitle,
  onNewDownload,
  searchQuery,
  onSearchChange,
}: TopBarProps) {
  const [focused, setFocused] = useState(false)

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
  }

  return (
    <header
      className="fixed top-0 right-0 flex items-center px-6 gap-4 z-20 border-b"
      style={{
        left: 280,
        height: 64,
        background: 'linear-gradient(180deg, #ffffff 0%, #fefcf8 100%)',
        borderColor: '#e2e8f0',
      }}
    >
      {/* Page title */}
      <div className="shrink-0 mr-2">
        <h1
          className="text-xl leading-tight"
          style={{
            color: '#0f172a',
            fontFamily: 'Inter, system-ui, sans-serif',
            fontWeight: 800,
          }}
        >
          {title}
        </h1>
        <p className="text-xs" style={{ color: '#94a3b8' }}>
          {subtitle}
        </p>
      </div>

      {/* Search input */}
      <form onSubmit={handleSubmit} className="flex-1 max-w-xl">
        <div
          className="flex items-center gap-2 px-3 py-1.5 rounded-lg"
          style={{
            backgroundColor: '#f8fafc',
            border: `1px solid ${focused ? '#7c3aed' : '#e2e8f0'}`,
            transition: 'border-color 0.15s',
          }}
        >
          <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <circle cx="7" cy="7" r="4.5" stroke="#cbd5e1" strokeWidth="1.5" />
            <path d="M10.5 10.5l3 3" stroke="#cbd5e1" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            placeholder="Search downloads, paste link, or ask Atlas..."
            className="flex-1 bg-transparent text-sm outline-none"
            style={{ color: '#0f172a' }}
          />
        </div>
      </form>

      <div className="flex-1" />

      {/* + New Download — purple */}
      <button
        onClick={onNewDownload}
        className="px-4 py-2 rounded-lg text-sm font-semibold transition-all shrink-0"
        style={{
          background: 'linear-gradient(135deg, #7c3aed 0%, #6d28d9 100%)',
          color: '#ffffff',
          border: 'none',
          boxShadow: '0 2px 8px rgba(124,58,237,0.35)',
        }}
      >
        + New Download
      </button>

      {/* Notification bell */}
      <button
        aria-label="Notifications"
        title="Notifications"
        className="w-9 h-9 flex items-center justify-center rounded-lg transition-colors shrink-0"
        style={{ backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', color: '#64748b' }}
      >
        <BellIcon />
      </button>

      {/* User / profile */}
      <button
        aria-label="Profile"
        title="Profile"
        className="w-9 h-9 flex items-center justify-center rounded-lg transition-colors shrink-0"
        style={{ backgroundColor: '#f8fafc', border: '1px solid #e2e8f0', color: '#64748b' }}
      >
        <UserIcon />
      </button>
    </header>
  )
}

function BellIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <path
        d="M10 2a6 6 0 0 0-6 6v2.5L2.5 13h15L16 10.5V8a6 6 0 0 0-6-6z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M8.5 17a1.5 1.5 0 0 0 3 0"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}

function UserIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <circle cx="10" cy="7" r="3.5" stroke="currentColor" strokeWidth="1.5" />
      <path
        d="M3 18c0-3.866 3.134-7 7-7s7 3.134 7 7"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}
