/**
 * SearchPage – Atlas Media Search Hub.
 *
 * Features:
 * - Large centered search bar with amber focus ring
 * - Platform toggle pills: All / YouTube / SoundCloud / Web
 * - MediaResultCard grid for results
 * - URL paste detection: auto-inspect on paste of http(s) URL (debounced 400 ms)
 * - Recent searches in localStorage (key: atlas_recent_searches, last 5)
 * - Ctrl+K keyboard shortcut to focus search input
 * - MediaInspectModal for format inspection (only rendered when inspectData is set)
 * - Quick download via createDownload
 */

import { FormEvent, useEffect, useRef, useState } from 'react'
import {
  AtlasApiError,
  createDownload,
  inspectUrl,
  searchMedia,
} from '../api/client'
import type { MediaInspectResult, MediaSearchResult } from '../api/client'
import MediaResultCard from '../components/MediaResultCard'
import MediaInspectModal from '../components/MediaInspectModal'

type Platform = 'all' | 'youtube' | 'soundcloud' | 'web'

const PLATFORMS: { value: Platform; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'youtube', label: 'YouTube' },
  { value: 'soundcloud', label: 'SoundCloud' },
  { value: 'web', label: 'Web' },
]

const RECENT_KEY = 'atlas_recent_searches'
const MAX_RECENT = 5
const INSPECT_DEBOUNCE_MS = 400

function loadRecentSearches(): string[] {
  try {
    const raw = localStorage.getItem(RECENT_KEY)
    return raw ? (JSON.parse(raw) as string[]) : []
  } catch {
    return []
  }
}

function saveRecentSearch(query: string): void {
  const existing = loadRecentSearches().filter((q) => q !== query)
  const updated = [query, ...existing].slice(0, MAX_RECENT)
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify(updated))
  } catch {
    // quota exceeded – ignore
  }
}

function isHttpUrl(value: string): boolean {
  return value.startsWith('http://') || value.startsWith('https://')
}

// Atlas globe SVG for empty state
function AtlasGlobe() {
  return (
    <svg
      width="80"
      height="80"
      viewBox="0 0 80 80"
      fill="none"
      style={{ marginBottom: 16, opacity: 0.6 }}
      aria-hidden="true"
    >
      <circle cx="40" cy="40" r="30" stroke="#8b5cf6" strokeWidth="2" />
      <ellipse cx="40" cy="40" rx="16" ry="30" stroke="#8b5cf6" strokeWidth="1.5" />
      <line x1="10" y1="40" x2="70" y2="40" stroke="#8b5cf6" strokeWidth="1.5" />
    </svg>
  )
}

export default function SearchPage() {
  const [query, setQuery] = useState('')
  const [platform, setPlatform] = useState<Platform>('all')
  const [results, setResults] = useState<MediaSearchResult[]>([])
  const [searching, setSearching] = useState(false)
  const [searched, setSearched] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [focused, setFocused] = useState(false)
  const [recentSearches, setRecentSearches] = useState<string[]>([])
  const [toastMessage, setToastMessage] = useState<string | null>(null)

  // Inspect modal state
  const [inspectUrl_state, setInspectUrl] = useState<string | null>(null)
  const [inspectData, setInspectData] = useState<MediaInspectResult | null>(null)
  const [inspecting, setInspecting] = useState(false)

  const inputRef = useRef<HTMLInputElement>(null)
  // Debounce timer for auto-inspect
  const inspectDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  // AbortController for in-flight inspect requests
  const inspectAbortRef = useRef<AbortController | null>(null)

  // Load recent searches on mount
  useEffect(() => {
    setRecentSearches(loadRecentSearches())
  }, [])

  // Ctrl+K focuses search input
  useEffect(() => {
    function handleGlobalKey(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault()
        inputRef.current?.focus()
      }
    }
    window.addEventListener('keydown', handleGlobalKey)
    return () => window.removeEventListener('keydown', handleGlobalKey)
  }, [])

  function showToast(msg: string) {
    setToastMessage(msg)
    setTimeout(() => setToastMessage(null), 3000)
  }

  async function runSearch(q: string, plt: Platform) {
    if (!q.trim()) return
    setError(null)
    setSearching(true)
    setSearched(false)
    setResults([])
    saveRecentSearch(q.trim())
    setRecentSearches(loadRecentSearches())

    try {
      const resp = await searchMedia(q.trim(), plt, 12)
      setResults(resp.results)
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Search failed')
    } finally {
      setSearching(false)
      setSearched(true)
    }
  }

  async function handleSearch(e: FormEvent) {
    e.preventDefault()
    if (isHttpUrl(query)) {
      await openInspect(query)
      return
    }
    await runSearch(query, platform)
  }

  async function openInspect(url: string) {
    // Cancel any in-flight inspect request.
    if (inspectAbortRef.current) {
      inspectAbortRef.current.abort()
    }
    const controller = new AbortController()
    inspectAbortRef.current = controller

    setInspectUrl(url)
    setInspectData(null)
    setInspecting(true)
    try {
      const result = await inspectUrl(url)
      if (!controller.signal.aborted) {
        setInspectData(result)
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(err instanceof AtlasApiError ? err.message : 'Inspect failed')
        setInspectUrl(null)
      }
    } finally {
      if (!controller.signal.aborted) {
        setInspecting(false)
      }
    }
  }

  function handleInputChange(value: string) {
    setQuery(value)
    if (isHttpUrl(value)) {
      // Debounce the auto-inspect to avoid a request per keystroke.
      if (inspectDebounceRef.current !== null) {
        clearTimeout(inspectDebounceRef.current)
      }
      inspectDebounceRef.current = setTimeout(() => {
        inspectDebounceRef.current = null
        openInspect(value)
      }, INSPECT_DEBOUNCE_MS)
    }
  }

  async function handleQuickDownload(url: string) {
    try {
      await createDownload({ url })
      showToast('Download queued successfully.')
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Download failed')
    }
  }

  const showRecentChips = focused && query === '' && recentSearches.length > 0

  return (
    <>
      {/* Fixed top bar */}
      <header
        className="border-b border-shell-border"
        style={{
          position: 'fixed',
          top: 0,
          left: 220,
          right: 0,
          height: 64,
          zIndex: 20,
          background: 'linear-gradient(180deg,#0c0c18 0%,#0f0f1a 100%)',
          display: 'flex',
          alignItems: 'center',
          padding: '0 24px',
        }}
      >
        <h1
          style={{
            color: '#e2e8f0',
            fontFamily: 'Inter, sans-serif',
            fontWeight: 800,
            fontSize: 20,
          }}
        >
          Search
        </h1>
      </header>

      {/* Main content area */}
      <main
        style={{
          paddingTop: 80,
          paddingBottom: 60,
          paddingLeft: 24,
          paddingRight: 24,
          minHeight: '100vh',
          background: 'transparent',
        }}
      >
        {/* Error banner */}
        {error && (
          <div
            style={{
              backgroundColor: 'rgba(239,68,68,0.1)',
              border: '1px solid rgba(239,68,68,0.3)',
              borderRadius: 8,
              padding: '8px 14px',
              color: '#fca5a5',
              fontSize: 12,
              marginBottom: 16,
              display: 'flex',
              justifyContent: 'space-between',
            }}
          >
            <span>{error}</span>
            <button
              type="button"
              onClick={() => setError(null)}
              style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#fca5a5', fontSize: 16 }}
            >
              &times;
            </button>
          </div>
        )}

        {/* Toast */}
        {toastMessage && (
          <div
            style={{
              backgroundColor: 'rgba(52,211,153,0.1)',
              border: '1px solid rgba(52,211,153,0.3)',
              borderRadius: 8,
              padding: '8px 14px',
              color: '#6ee7b7',
              fontSize: 12,
              marginBottom: 16,
            }}
          >
            {toastMessage}
          </div>
        )}

        {/* Centered search area */}
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            marginBottom: 32,
          }}
        >
          {/* Large search form */}
          <form
            onSubmit={handleSearch}
            style={{ width: '100%', maxWidth: 640, position: 'relative' }}
          >
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                backgroundColor: '#13131f',
                border: `2px solid ${focused ? '#7c3aed' : '#1e1b4b'}`,
                borderRadius: 9999,
                padding: '0 16px',
                minHeight: 48,
                boxShadow: focused ? '0 0 0 2px rgba(124,58,237,0.3)' : 'none',
                transition: 'border-color 0.15s, box-shadow 0.15s',
              }}
            >
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" style={{ flexShrink: 0 }}>
                <circle cx="7" cy="7" r="4.5" stroke="#6d6d8a" strokeWidth="1.5" />
                <path d="M10.5 10.5l3 3" stroke="#6d6d8a" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => handleInputChange(e.target.value)}
                onFocus={() => setFocused(true)}
                onBlur={() => setTimeout(() => setFocused(false), 150)}
                placeholder="Search music, videos, or paste a URL..."
                style={{
                  flex: 1,
                  background: 'none',
                  border: 'none',
                  outline: 'none',
                  fontSize: 15,
                  color: '#e2e8f0',
                  fontFamily: 'Inter, sans-serif',
                  padding: '10px 0',
                }}
              />
              {query && (
                <button
                  type="button"
                  onClick={() => { setQuery(''); setResults([]); setSearched(false) }}
                  style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#6d6d8a', fontSize: 18, lineHeight: 1, padding: 0 }}
                >
                  &times;
                </button>
              )}
              <button
                type="submit"
                disabled={searching || inspecting}
                style={{
                  padding: '6px 20px',
                  background: searching || inspecting
                    ? '#1e1b4b'
                    : 'linear-gradient(135deg, #7c3aed 0%, #4f46e5 100%)',
                  color: '#ffffff',
                  border: 'none',
                  borderRadius: 9999,
                  fontSize: 13,
                  fontWeight: 600,
                  fontFamily: 'Inter, sans-serif',
                  cursor: searching || inspecting ? 'not-allowed' : 'pointer',
                  flexShrink: 0,
                  transition: 'background 0.15s',
                }}
              >
                {searching ? 'Searching...' : inspecting ? 'Inspecting...' : 'Search'}
              </button>
            </div>

            {/* Recent searches chips */}
            {showRecentChips && (
              <div
                style={{
                  position: 'absolute',
                  top: 'calc(100% + 4px)',
                  left: 0,
                  right: 0,
                  backgroundColor: '#13131f',
                  border: '1px solid #1e1b4b',
                  borderRadius: 12,
                  padding: '8px 12px',
                  boxShadow: '0 4px 16px rgba(0,0,0,0.4)',
                  zIndex: 30,
                  display: 'flex',
                  flexWrap: 'wrap',
                  gap: 6,
                }}
              >
                {recentSearches.map((r) => (
                  <button
                    key={r}
                    type="button"
                    onMouseDown={() => {
                      setQuery(r)
                      runSearch(r, platform)
                    }}
                    style={{
                      padding: '4px 12px',
                      borderRadius: 20,
                      border: '1px solid #7c3aed',
                      backgroundColor: 'rgba(124,58,237,0.15)',
                      color: '#c4b5fd',
                      fontSize: 12,
                      fontFamily: 'Inter, sans-serif',
                      cursor: 'pointer',
                    }}
                  >
                    {r}
                  </button>
                ))}
              </div>
            )}
          </form>

          {/* Platform toggle pills */}
          <div style={{ display: 'flex', gap: 6, marginTop: 12 }}>
            {PLATFORMS.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => { setPlatform(p.value); if (searched) runSearch(query, p.value) }}
                style={{
                  padding: '5px 14px',
                  borderRadius: 20,
                  fontSize: 12,
                  fontFamily: 'Inter, sans-serif',
                  fontWeight: platform === p.value ? 600 : 400,
                  border: `1px solid ${platform === p.value ? '#7c3aed' : '#1e1b4b'}`,
                  backgroundColor: platform === p.value ? 'rgba(124,58,237,0.15)' : '#13131f',
                  color: platform === p.value ? '#c4b5fd' : '#6d6d8a',
                  cursor: 'pointer',
                  transition: 'all 0.15s',
                }}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {/* Empty state */}
        {!searched && !searching && results.length === 0 && (
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              paddingTop: 40,
              textAlign: 'center',
            }}
          >
            <AtlasGlobe />
            <p
              style={{
                color: '#e2e8f0',
                fontFamily: 'Inter, sans-serif',
                fontWeight: 700,
                fontSize: 20,
                marginBottom: 8,
              }}
            >
              Discover and download anything
            </p>
            <p style={{ color: '#6d6d8a', fontSize: 14, maxWidth: 420 }}>
              Search for music and videos across YouTube, SoundCloud, and the web. Paste a URL to inspect available formats before downloading.
            </p>
            <p style={{ color: '#4a4a6a', fontSize: 11, marginTop: 12 }}>
              Press <kbd style={{ padding: '1px 5px', borderRadius: 4, border: '1px solid #1e1b4b', fontFamily: 'monospace', fontSize: 11, backgroundColor: '#13131f', color: '#a5b4fc' }}>Ctrl+K</kbd> to focus search
            </p>
            {/* Coming-soon badge */}
            <div
              style={{
                marginTop: 20,
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '5px 14px',
                borderRadius: 20,
                border: '1px solid rgba(124,58,237,0.4)',
                backgroundColor: 'rgba(124,58,237,0.1)',
                color: '#c4b5fd',
                fontSize: 11,
                fontFamily: 'Inter, sans-serif',
                fontWeight: 600,
                letterSpacing: '1px',
              }}
            >
              <span style={{ width: 6, height: 6, borderRadius: '50%', backgroundColor: '#8b5cf6', display: 'inline-block' }} />
              More sources coming soon
            </div>
          </div>
        )}

        {/* Loading state */}
        {searching && (
          <div style={{ textAlign: 'center', paddingTop: 20, color: '#6d6d8a', fontSize: 14 }}>
            Searching...
          </div>
        )}

        {/* Inline inspect loading indicator */}
        {inspecting && !inspectData && (
          <div style={{ textAlign: 'center', paddingTop: 20, color: '#6d6d8a', fontSize: 14 }}>
            Inspecting URL...
          </div>
        )}

        {/* No results */}
        {searched && !searching && results.length === 0 && (
          <div style={{ textAlign: 'center', paddingTop: 40 }}>
            <p style={{ color: '#6d6d8a', fontSize: 14 }}>
              No results for <strong style={{ color: '#a5b4fc' }}>&ldquo;{query}&rdquo;</strong>.
            </p>
          </div>
        )}

        {/* Results grid */}
        {results.length > 0 && !searching && (
          <>
            <p
              style={{
                color: '#6d6d8a',
                fontSize: 11,
                fontFamily: 'Inter, sans-serif',
                fontWeight: 600,
                letterSpacing: '1.5px',
                textTransform: 'uppercase',
                marginBottom: 12,
              }}
            >
              {results.length} result{results.length !== 1 ? 's' : ''}
            </p>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))',
                gap: 16,
              }}
            >
              {results.map((r, i) => (
                <MediaResultCard
                  key={`${r.url}-${i}`}
                  result={r}
                  onInspect={openInspect}
                  onQuickDownload={handleQuickDownload}
                />
              ))}
            </div>
          </>
        )}
      </main>

      {/* Inspect modal – only rendered once inspectData is available */}
      {inspectUrl_state && inspectData && (
        <MediaInspectModal
          url={inspectUrl_state}
          initialData={inspectData}
          onClose={() => { setInspectUrl(null); setInspectData(null) }}
          onDownload={(_url, _fmtId) => {
            showToast('Download queued')
          }}
        />
      )}
    </>
  )
}
