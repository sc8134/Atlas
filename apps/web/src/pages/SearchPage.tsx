/**
 * SearchPage – Atlas Media Search Hub.
 *
 * Features:
 * - Supported Sites banner (15 platform chips)
 * - Large centered search bar with purple focus ring
 * - Platform toggle pills: All / YouTube / SoundCloud / Web
 * - MediaResultCard grid for results
 * - URL paste detection: auto-inspect on paste of http(s) URL (debounced 400 ms)
 * - Recent searches in localStorage (key: atlas_recent_searches, last 5)
 * - Ctrl+K keyboard shortcut to focus search input
 * - MediaInspectModal for format inspection
 * - Quick download via createDownload
 * - File Downloads section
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

// ─── Supported Sites Data ─────────────────────────────────────────────────

interface SiteInfo {
  name: string
  color: string
  icon: React.ReactNode
}

function PlatformIcon({ color, children }: { color: string; children?: React.ReactNode }) {
  return (
    <div
      style={{
        width: 32,
        height: 32,
        borderRadius: '50%',
        backgroundColor: color,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexShrink: 0,
      }}
    >
      {children}
    </div>
  )
}

const SUPPORTED_SITES: SiteInfo[] = [
  {
    name: 'YouTube',
    color: '#FF0000',
    icon: (
      <PlatformIcon color="#FF0000">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
          <polygon points="5,3 11,7 5,11" fill="#ffffff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'SoundCloud',
    color: '#FF5500',
    icon: (
      <PlatformIcon color="#FF5500">
        <svg width="14" height="8" viewBox="0 0 14 8" fill="none">
          <path d="M1 7 Q2 4 3 7 Q4 2 5 7 Q6 1 7 7 Q8 3 9 7 Q10 0 11 7 Q12 2 13 7" stroke="#fff" strokeWidth="1.4" strokeLinecap="round" fill="none" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Vimeo',
    color: '#1AB7EA',
    icon: (
      <PlatformIcon color="#1AB7EA">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
          <path d="M2 4.5c.1-2.1 1.5-3 2.8-3C6.8 1.5 7.6 2.8 7 5c-.6 2-2 4.5-2.5 5C4 10.6 3.3 9 2.8 7.5" stroke="#fff" strokeWidth="1.3" fill="none" />
          <path d="M7 5c.5-2.5 2-3.5 3.5-3.5 2 0 2.5 1.8 1.5 4C11 7.5 9.5 10 8.5 10" stroke="#fff" strokeWidth="1.3" fill="none" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Dailymotion',
    color: '#0066DC',
    icon: (
      <PlatformIcon color="#0066DC">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
          <circle cx="7" cy="7" r="4" stroke="#fff" strokeWidth="1.5" fill="none" />
          <polygon points="5.5,5 9.5,7 5.5,9" fill="#fff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Twitter/X',
    color: '#000000',
    icon: (
      <PlatformIcon color="#222222">
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
          <path d="M1 1l10 10M11 1L1 11" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Instagram',
    color: '#E1306C',
    icon: (
      <PlatformIcon color="#E1306C">
        <svg width="13" height="13" viewBox="0 0 13 13" fill="none">
          <rect x="1.5" y="1.5" width="10" height="10" rx="3" stroke="#fff" strokeWidth="1.4" fill="none" />
          <circle cx="6.5" cy="6.5" r="2.5" stroke="#fff" strokeWidth="1.3" fill="none" />
          <circle cx="10" cy="3" r="0.8" fill="#fff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Facebook',
    color: '#1877F2',
    icon: (
      <PlatformIcon color="#1877F2">
        <svg width="10" height="14" viewBox="0 0 10 14" fill="none">
          <path d="M6.5 2H8.5V0H6.5C4.8 0 3.5 1.3 3.5 3V5H1.5V7H3.5V14H5.5V7H7.5L8 5H5.5V3C5.5 2.4 5.9 2 6.5 2Z" fill="#fff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'TikTok',
    color: '#010101',
    icon: (
      <PlatformIcon color="#111111">
        <svg width="12" height="14" viewBox="0 0 12 14" fill="none">
          <path d="M8 1C8 1 8.5 4 11 4V7C11 7 9 7 8 6V10.5C8 12.4 6.4 14 4.5 14C2.6 14 1 12.4 1 10.5C1 8.6 2.6 7 4.5 7C4.7 7 4.9 7 5 7.1V10.1C4.8 10 4.7 10 4.5 10C4.2 10 4 10.2 4 10.5C4 10.8 4.2 11 4.5 11C4.8 11 5 10.8 5 10.5V1H8Z" fill="#fff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Twitch',
    color: '#9146FF',
    icon: (
      <PlatformIcon color="#9146FF">
        <svg width="12" height="13" viewBox="0 0 12 13" fill="none">
          <path d="M1 1L0 4V12H3V13H5L6 12H8L11 9V1H1ZM10 8.5L8 10H5.5L4.5 11H3.5V10H1V2H10V8.5Z" fill="#fff" />
          <rect x="4.5" y="4" width="1" height="3" fill="#fff" />
          <rect x="7" y="4" width="1" height="3" fill="#fff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Bilibili',
    color: '#00A1D6',
    icon: (
      <PlatformIcon color="#00A1D6">
        <svg width="14" height="12" viewBox="0 0 14 12" fill="none">
          <rect x="1" y="3" width="12" height="8" rx="2" stroke="#fff" strokeWidth="1.3" fill="none" />
          <circle cx="4.5" cy="7" r="1.2" fill="#fff" />
          <circle cx="9.5" cy="7" r="1.2" fill="#fff" />
          <path d="M3 1L5 3M11 1L9 3" stroke="#fff" strokeWidth="1.3" strokeLinecap="round" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Niconico',
    color: '#252525',
    icon: (
      <PlatformIcon color="#333333">
        <svg width="14" height="10" viewBox="0 0 14 10" fill="none">
          <rect x="1" y="1" width="12" height="8" rx="2" stroke="#fff" strokeWidth="1.3" fill="none" />
          <polygon points="5,3 10,5 5,7" fill="#fff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Rumble',
    color: '#85C742',
    icon: (
      <PlatformIcon color="#85C742">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
          <circle cx="7" cy="7" r="5.5" stroke="#fff" strokeWidth="1.3" fill="none" />
          <polygon points="5,4.5 10,7 5,9.5" fill="#fff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Odysee',
    color: '#E50054',
    icon: (
      <PlatformIcon color="#E50054">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none">
          <circle cx="7" cy="7" r="5" stroke="#fff" strokeWidth="1.3" fill="none" />
          <circle cx="7" cy="7" r="2" fill="#fff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Bandcamp',
    color: '#1DA0C3',
    icon: (
      <PlatformIcon color="#1DA0C3">
        <svg width="14" height="10" viewBox="0 0 14 10" fill="none">
          <polygon points="0,10 5.5,0 14,0 8.5,10" fill="#fff" />
        </svg>
      </PlatformIcon>
    ),
  },
  {
    name: 'Mixcloud',
    color: '#52AAD8',
    icon: (
      <PlatformIcon color="#52AAD8">
        <svg width="14" height="8" viewBox="0 0 14 8" fill="none">
          <path d="M2 7 Q3.5 1 5 7 Q6.5 1 8 7 Q9.5 1 11 7" stroke="#fff" strokeWidth="1.4" strokeLinecap="round" fill="none" />
        </svg>
      </PlatformIcon>
    ),
  },
]

// ─── File Types Data ───────────────────────────────────────────────────────

interface FileTypeInfo {
  ext: string
  color: string
  darkText?: boolean
}

const FILE_TYPES: FileTypeInfo[] = [
  { ext: 'PDF',  color: '#E74C3C' },
  { ext: 'ZIP',  color: '#F39C12' },
  { ext: 'RAR',  color: '#8E44AD' },
  { ext: 'TAR',  color: '#16A085' },
  { ext: 'EXE',  color: '#2980B9' },
  { ext: 'MSI',  color: '#1ABC9C' },
  { ext: 'ISO',  color: '#34495E' },
  { ext: 'DOCX', color: '#2B579A' },
  { ext: 'XLSX', color: '#217346' },
  { ext: 'JSON', color: '#F0DB4F', darkText: true },
  { ext: 'CSV',  color: '#27AE60' },
  { ext: 'MP3',  color: '#FF6B35' },
  { ext: 'MP4',  color: '#E50914' },
  { ext: 'MKV',  color: '#5C6BC0' },
]

// ─── Sub-components ────────────────────────────────────────────────────────

function SupportedSitesBanner() {
  return (
    <div
      style={{
        backgroundColor: '#13131f',
        border: '1px solid #1e1b4b',
        borderRadius: 16,
        padding: '20px 24px',
        marginBottom: 24,
      }}
    >
      <h2
        style={{
          color: '#e2e8f0',
          fontFamily: 'Inter, sans-serif',
          fontWeight: 700,
          fontSize: 14,
          marginBottom: 4,
        }}
      >
        Video &amp; Audio — Supported Sites
      </h2>
      <p style={{ color: '#6d6d8a', fontSize: 12, marginBottom: 16 }}>
        Search Hub works with these platforms via yt-dlp. my-dl can download from any site.
      </p>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(130px, 1fr))',
          gap: 8,
        }}
      >
        {SUPPORTED_SITES.map((site) => (
          <div
            key={site.name}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              padding: '6px 10px',
              borderRadius: 8,
              backgroundColor: '#0c0c18',
              border: '1px solid #1e1b4b',
            }}
          >
            {site.icon}
            <span
              style={{
                color: '#e2e8f0',
                fontSize: 12,
                fontFamily: 'Inter, sans-serif',
                fontWeight: 500,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}
            >
              {site.name}
            </span>
          </div>
        ))}
      </div>
      <p style={{ color: '#4a4a6a', fontSize: 11, marginTop: 14 }}>
        Search Hub is for video &amp; audio. my-dl can download from any site without violating terms.
      </p>
    </div>
  )
}

function FileDownloadsSection() {
  return (
    <div
      style={{
        backgroundColor: '#13131f',
        border: '1px solid #1e1b4b',
        borderRadius: 16,
        padding: '20px 24px',
        marginTop: 24,
      }}
    >
      <h2
        style={{
          color: '#e2e8f0',
          fontFamily: 'Inter, sans-serif',
          fontWeight: 700,
          fontSize: 14,
          marginBottom: 4,
        }}
      >
        Direct File Downloads — paste any direct link
      </h2>
      <p style={{ color: '#6d6d8a', fontSize: 12, marginBottom: 16 }}>
        my-dl can download these file types directly from any URL:
      </p>
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 8,
        }}
      >
        {FILE_TYPES.map((ft) => (
          <div
            key={ft.ext}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              padding: '5px 10px',
              borderRadius: 6,
              backgroundColor: '#0c0c18',
              border: '1px solid #1e1b4b',
            }}
          >
            <div
              style={{
                width: 18,
                height: 18,
                borderRadius: 3,
                backgroundColor: ft.color,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0,
              }}
            >
              <span
                style={{
                  fontSize: 7,
                  fontWeight: 800,
                  color: ft.darkText ? '#1a1a1a' : '#ffffff',
                  fontFamily: 'Inter, sans-serif',
                  letterSpacing: '-0.3px',
                }}
              >
                {ft.ext.length <= 3 ? ft.ext : ft.ext.slice(0, 3)}
              </span>
            </div>
            <span
              style={{
                color: '#e2e8f0',
                fontSize: 12,
                fontFamily: 'Inter, sans-serif',
                fontWeight: 500,
              }}
            >
              {ft.ext}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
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

// ─── Main Page ─────────────────────────────────────────────────────────────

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
  const inspectDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const inspectAbortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    setRecentSearches(loadRecentSearches())
  }, [])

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
  const hasResults = results.length > 0 && !searching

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

        {/* ── No-search state: Supported Sites → Search bar → File Downloads ── */}
        {!searched && !searching && results.length === 0 && (
          <>
            <SupportedSitesBanner />

            {/* Centered search area */}
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', marginBottom: 32 }}>
              <SearchBar
                query={query}
                focused={focused}
                searching={searching}
                inspecting={inspecting}
                showRecentChips={showRecentChips}
                recentSearches={recentSearches}
                platform={platform}
                onSubmit={handleSearch}
                onChange={handleInputChange}
                onFocus={() => setFocused(true)}
                onBlur={() => setTimeout(() => setFocused(false), 150)}
                onClear={() => { setQuery(''); setResults([]); setSearched(false) }}
                onRecentSelect={(r) => { setQuery(r); runSearch(r, platform) }}
                inputRef={inputRef}
              />
              <PlatformPills
                platform={platform}
                searched={searched}
                query={query}
                onChange={(p) => { setPlatform(p); if (searched) runSearch(query, p) }}
              />
            </div>

            {/* Empty state hero */}
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', paddingTop: 20, textAlign: 'center' }}>
              <AtlasGlobe />
              <p style={{ color: '#e2e8f0', fontFamily: 'Inter, sans-serif', fontWeight: 700, fontSize: 20, marginBottom: 8 }}>
                Discover and download anything
              </p>
              <p style={{ color: '#6d6d8a', fontSize: 14, maxWidth: 420 }}>
                Search for music and videos across YouTube, SoundCloud, and the web. Paste a URL to inspect available formats before downloading.
              </p>
              <p style={{ color: '#4a4a6a', fontSize: 11, marginTop: 12 }}>
                Press <kbd style={{ padding: '1px 5px', borderRadius: 4, border: '1px solid #1e1b4b', fontFamily: 'monospace', fontSize: 11, backgroundColor: '#13131f', color: '#a5b4fc' }}>Ctrl+K</kbd> to focus search
              </p>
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

            <FileDownloadsSection />
          </>
        )}

        {/* ── Search active/results state ── */}
        {(searched || searching) && (
          <>
            {/* Search bar at top */}
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', marginBottom: 24 }}>
              <SearchBar
                query={query}
                focused={focused}
                searching={searching}
                inspecting={inspecting}
                showRecentChips={showRecentChips}
                recentSearches={recentSearches}
                platform={platform}
                onSubmit={handleSearch}
                onChange={handleInputChange}
                onFocus={() => setFocused(true)}
                onBlur={() => setTimeout(() => setFocused(false), 150)}
                onClear={() => { setQuery(''); setResults([]); setSearched(false) }}
                onRecentSelect={(r) => { setQuery(r); runSearch(r, platform) }}
                inputRef={inputRef}
              />
              <PlatformPills
                platform={platform}
                searched={searched}
                query={query}
                onChange={(p) => { setPlatform(p); if (searched) runSearch(query, p) }}
              />
            </div>

            {/* Supported Sites banner below search bar */}
            <SupportedSitesBanner />

            {/* Loading */}
            {searching && (
              <div style={{ textAlign: 'center', paddingTop: 20, color: '#6d6d8a', fontSize: 14 }}>
                Searching...
              </div>
            )}

            {/* Inline inspect loading */}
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
            {hasResults && (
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

            {/* File Downloads section at bottom */}
            <FileDownloadsSection />
          </>
        )}
      </main>

      {/* Inspect modal */}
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

// ─── Shared sub-components ─────────────────────────────────────────────────

interface SearchBarProps {
  query: string
  focused: boolean
  searching: boolean
  inspecting: boolean
  showRecentChips: boolean
  recentSearches: string[]
  platform: Platform
  onSubmit: (e: FormEvent) => void
  onChange: (v: string) => void
  onFocus: () => void
  onBlur: () => void
  onClear: () => void
  onRecentSelect: (r: string) => void
  inputRef: React.RefObject<HTMLInputElement>
}

function SearchBar({
  query, focused, searching, inspecting,
  showRecentChips, recentSearches,
  onSubmit, onChange, onFocus, onBlur, onClear, onRecentSelect,
  inputRef,
}: SearchBarProps) {
  return (
    <form onSubmit={onSubmit} style={{ width: '100%', maxWidth: 640, position: 'relative' }}>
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
          onChange={(e) => onChange(e.target.value)}
          onFocus={onFocus}
          onBlur={onBlur}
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
            onClick={onClear}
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
              onMouseDown={() => onRecentSelect(r)}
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
  )
}

interface PlatformPillsProps {
  platform: Platform
  searched: boolean
  query: string
  onChange: (p: Platform) => void
}

function PlatformPills({ platform, onChange }: PlatformPillsProps) {
  return (
    <div style={{ display: 'flex', gap: 6, marginTop: 12 }}>
      {PLATFORMS.map((p) => (
        <button
          key={p.value}
          type="button"
          onClick={() => onChange(p.value)}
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
  )
}
