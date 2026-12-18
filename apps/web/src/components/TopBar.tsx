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
      <form onSubmit={handleSubmit} className="flex-1 max-w-sm">
        <div
          className="flex items-center gap-2 px-3 py-1.5 rounded-lg"
          style={{
            backgroundColor: '#f8fafc',
            border: `1px solid ${focused ? '#f59e0b' : '#e2e8f0'}`,
            transition: 'border-color 0.15s',
          }}
        >
          <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
            <circle cx="7" cy="7" r="4.5" stroke="#cbd5e1" strokeWidth="1.5" />
            <path d="M10.5 10.5l3 3" stroke="#cbd5e1" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            onFocus={() => setFocused(true)}
            onBlur={() => setFocused(false)}
            placeholder="Search downloads..."
            className="flex-1 bg-transparent text-sm outline-none"
            style={{ color: '#0f172a' }}
          />
        </div>
      </form>

      <div className="flex-1" />

      {/* New Download button */}
      <button
        onClick={onNewDownload}
        className="px-4 py-2 rounded-lg text-sm font-semibold btn-amber-glow transition-all shrink-0"
        style={{ color: '#ffffff' }}
      >
        + New Download
      </button>
    </header>
  )
}
