import { FormEvent, useState } from 'react'

interface TopBarProps {
  title: string
  subtitle: string
  onNewDownload: () => void
  searchQuery: string
  onSearchChange: (q: string) => void
}

export default function TopBar({ title, subtitle, onNewDownload, searchQuery, onSearchChange }: TopBarProps) {
  const [focused, setFocused] = useState(false)

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
  }

  return (
    <header
      className="fixed top-0 left-[200px] right-0 h-16 flex items-center px-6 gap-4 z-20 border-b"
      style={{ backgroundColor: '#070d1a', borderColor: '#1e3a5f' }}
    >
      {/* Page title */}
      <div className="shrink-0 mr-2">
        <h1
          className="text-xl font-bold leading-tight"
          style={{ color: '#f1f5f9', fontFamily: '"Space Grotesk", sans-serif' }}
        >
          {title}
        </h1>
        <p className="text-xs" style={{ color: '#475569' }}>{subtitle}</p>
      </div>

      {/* Search input */}
      <form onSubmit={handleSubmit} className="flex-1 max-w-sm">
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => onSearchChange(e.target.value)}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          placeholder="Search downloads..."
          className="w-full px-3 py-1.5 rounded-lg text-sm outline-none transition-colors"
          style={{
            backgroundColor: '#0d1f3c',
            border: `1px solid ${focused ? '#06b6d4' : '#1e3a5f'}`,
            color: '#f1f5f9',
          }}
        />
      </form>

      <div className="flex-1" />

      {/* New Download button */}
      <button
        onClick={onNewDownload}
        className="px-4 py-1.5 rounded-lg text-sm font-semibold btn-amber-glow transition-all shrink-0"
        style={{ backgroundColor: '#f59e0b', color: '#0a0f1e' }}
      >
        + New Download
      </button>
    </header>
  )
}
