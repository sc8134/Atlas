import { FormEvent, useState } from 'react'
import { AtlasApiError, createDownload, searchContent } from '../api/client'
import NewDownloadModal from '../components/NewDownloadModal'

type Platform = 'all' | 'youtube' | 'web'

type SearchResult = {
  id: string
  title: string
  url: string
  source: string
  snippet: string
  thumbnail?: string
  duration?: string
  view_count?: number
}

function formatViews(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M views`
  if (n >= 1_000) return `${(n / 1_000).toFixed(0)}K views`
  return `${n} views`
}

function isValidUrl(s: string): boolean {
  try {
    const u = new URL(s)
    return u.protocol === 'http:' || u.protocol === 'https:'
  } catch {
    return false
  }
}

const PLATFORMS: { value: Platform; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'youtube', label: 'YouTube' },
  { value: 'web', label: 'Web' },
]

const SOURCE_API_MAP: Record<Platform, string> = {
  all: 'all',
  youtube: 'youtube',
  web: 'duckduckgo',
}

export default function SearchPage() {
  const [query, setQuery] = useState('')
  const [submitted, setSubmitted] = useState('')
  const [platform, setPlatform] = useState<Platform>('all')
  const [results, setResults] = useState<SearchResult[]>([])
  const downloading: string | null = null
  const [downloadDone, setDownloadDone] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [focused, setFocused] = useState(false)
  const [searching, setSearching] = useState(false)
  const [prefillUrl, setPrefillUrl] = useState<string | null>(null)

  async function handleSearch(e: FormEvent) {
    e.preventDefault()
    if (!query.trim()) return
    setError(null)
    const q = query.trim()
    setSubmitted(q)
    setSearching(true)
    setResults([])

    try {
      const resp = await searchContent(q, SOURCE_API_MAP[platform])
      setResults(
        resp.results.map((r, i) => ({
          id: `result-${i}`,
          title: String(r.title ?? r.url ?? ''),
          url: String(r.url ?? ''),
          source: String(r.source ?? 'web'),
          snippet: String(r.snippet ?? ''),
          thumbnail: r.thumbnail ?? '',
          duration: r.duration ?? '',
          view_count: r.view_count ?? 0,
        })),
      )
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Search failed')
      setResults([])
    } finally {
      setSearching(false)
    }
  }

  const isUrl = isValidUrl(submitted)
  const hasResults = results.length > 0 || isUrl

  return (
    <>
      {/* Fixed top bar */}
      <header
        style={{
          position: 'fixed',
          top: 0,
          right: 0,
          left: 280,
          height: 64,
          zIndex: 20,
          background: 'linear-gradient(180deg,#ffffff 0%,#fefcf8 100%)',
          borderBottom: '1px solid #e2e8f0',
          display: 'flex',
          alignItems: 'center',
          padding: '0 24px',
          gap: 16,
        }}
      >
        <h1
          style={{
            color: '#0f172a',
            fontFamily: 'Inter, sans-serif',
            fontWeight: 800,
            fontSize: 20,
            flexShrink: 0,
          }}
        >
          Search
        </h1>

        {/* Platform toggle */}
        <div style={{ display: 'flex', gap: 4, flexShrink: 0 }}>
          {PLATFORMS.map((p) => (
            <button
              key={p.value}
              type="button"
              onClick={() => setPlatform(p.value)}
              style={{
                padding: '4px 12px',
                borderRadius: 20,
                fontSize: 12,
                fontFamily: 'Inter, sans-serif',
                fontWeight: platform === p.value ? 600 : 400,
                border: `1px solid ${platform === p.value ? '#f59e0b' : '#e2e8f0'}`,
                backgroundColor: platform === p.value ? 'rgba(245,158,11,0.1)' : '#f8fafc',
                color: platform === p.value ? '#b45309' : '#64748b',
                cursor: 'pointer',
                transition: 'all 0.15s',
              }}
            >
              {p.label}
            </button>
          ))}
        </div>

        {/* Main search form */}
        <form
          onSubmit={handleSearch}
          style={{ flex: 1, maxWidth: 500, display: 'flex', gap: 8 }}
        >
          <div
            style={{
              flex: 1,
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              backgroundColor: '#f8fafc',
              border: `1px solid ${focused ? '#f59e0b' : '#e2e8f0'}`,
              borderRadius: 8,
              padding: '0 12px',
              transition: 'border-color 0.15s',
            }}
          >
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none" style={{ flexShrink: 0 }}>
              <circle cx="7" cy="7" r="4.5" stroke="#cbd5e1" strokeWidth="1.5" />
              <path d="M10.5 10.5l3 3" stroke="#cbd5e1" strokeWidth="1.5" strokeLinecap="round" />
            </svg>
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onFocus={() => setFocused(true)}
              onBlur={() => setFocused(false)}
              placeholder={
                platform === 'youtube'
                  ? 'Search YouTube...'
                  : 'Search or paste a URL to download...'
              }
              style={{
                flex: 1,
                background: 'none',
                border: 'none',
                outline: 'none',
                fontSize: 13,
                color: '#0f172a',
                padding: '8px 0',
              }}
            />
            {query && (
              <button
                type="button"
                onClick={() => { setQuery(''); setSubmitted(''); setResults([]) }}
                style={{
                  background: 'none',
                  border: 'none',
                  cursor: 'pointer',
                  color: '#94a3b8',
                  fontSize: 16,
                  lineHeight: 1,
                  padding: 0,
                }}
              >
                &times;
              </button>
            )}
          </div>
          <button
            type="submit"
            disabled={searching}
            style={{
              padding: '0 18px',
              backgroundColor: searching ? '#fde68a' : '#f59e0b',
              color: '#ffffff',
              border: 'none',
              borderRadius: 8,
              fontSize: 13,
              fontWeight: 600,
              fontFamily: 'Inter, sans-serif',
              cursor: searching ? 'not-allowed' : 'pointer',
              flexShrink: 0,
              transition: 'background-color 0.15s',
            }}
          >
            {searching ? 'Searching...' : 'Search'}
          </button>
        </form>
      </header>

      <main
        className="page-fade"
        style={{
          paddingTop: 80,
          paddingBottom: 60,
          paddingLeft: 24,
          paddingRight: 24,
          minHeight: '100vh',
        }}
      >
        {error && (
          <div
            style={{
              backgroundColor: 'rgba(254,202,202,0.3)',
              border: '1px solid #fecaca',
              borderRadius: 8,
              padding: '8px 14px',
              color: '#991b1b',
              fontSize: 12,
              marginBottom: 16,
              display: 'flex',
              justifyContent: 'space-between',
            }}
          >
            <span>{error}</span>
            <button
              onClick={() => setError(null)}
              style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#991b1b', fontSize: 16 }}
            >
              &times;
            </button>
          </div>
        )}

        {downloadDone && (
          <div
            style={{
              backgroundColor: 'rgba(240,253,244,0.8)',
              border: '1px solid #bbf7d0',
              borderRadius: 8,
              padding: '8px 14px',
              color: '#166534',
              fontSize: 12,
              marginBottom: 16,
            }}
          >
            Download queued successfully.
          </div>
        )}

        {/* Empty state */}
        {!submitted && (
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              paddingTop: 80,
              textAlign: 'center',
            }}
          >
            <svg width="72" height="72" viewBox="0 0 72 72" fill="none" style={{ marginBottom: 20, opacity: 0.35 }}>
              <circle cx="32" cy="32" r="22" stroke="#f59e0b" strokeWidth="2" />
              <path d="M48 48l14 14" stroke="#f59e0b" strokeWidth="3" strokeLinecap="round" />
            </svg>
            <p
              style={{
                color: '#0f172a',
                fontFamily: 'Inter, sans-serif',
                fontWeight: 700,
                fontSize: 18,
                marginBottom: 8,
              }}
            >
              {platform === 'youtube' ? 'Search YouTube' : 'Search downloads and the web'}
            </p>
            <p style={{ color: '#94a3b8', fontSize: 14, maxWidth: 400 }}>
              {platform === 'youtube'
                ? 'Find YouTube videos by title, channel, or topic. Click Download to queue any result.'
                : 'Type a filename or keyword to find past downloads and web results, or paste any URL to queue it for download.'}
            </p>
          </div>
        )}

        {submitted && searching && (
          <div style={{ paddingTop: 20, color: '#94a3b8', fontSize: 13 }}>Searching...</div>
        )}

        {submitted && !searching && !hasResults && (
          <div style={{ paddingTop: 40, textAlign: 'center' }}>
            <p style={{ color: '#94a3b8', fontSize: 14 }}>
              No results for <strong style={{ color: '#64748b' }}>&ldquo;{submitted}&rdquo;</strong>.
            </p>
            {!isUrl && (
              <p style={{ color: '#94a3b8', fontSize: 13, marginTop: 6 }}>
                Tip: paste a full URL to download it directly.
              </p>
            )}
          </div>
        )}

        {submitted && !searching && hasResults && (
          <div>
            <p
              style={{
                color: '#94a3b8',
                fontSize: 11,
                fontFamily: 'Inter, sans-serif',
                fontWeight: 600,
                letterSpacing: '1.5px',
                textTransform: 'uppercase',
                marginBottom: 12,
              }}
            >
              {results.length} result{results.length !== 1 ? 's' : ''}{isUrl ? ' + direct download' : ''}
            </p>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {/* Direct URL card */}
              {isUrl && (
                <div
                  style={{
                    backgroundColor: '#fffbf0',
                    border: '1.5px solid #fde68a',
                    borderRadius: 10,
                    padding: '14px 16px',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 12,
                  }}
                >
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <p style={{ color: '#b45309', fontSize: 11, fontWeight: 600, fontFamily: 'Inter, sans-serif', letterSpacing: '1px', textTransform: 'uppercase', marginBottom: 4 }}>
                      Direct Download
                    </p>
                    <p style={{ color: '#0f172a', fontSize: 13, fontFamily: '"JetBrains Mono", monospace', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={submitted}>
                      {submitted}
                    </p>
                  </div>
                  <button
                    onClick={() => setPrefillUrl(submitted)}
                    style={{
                      padding: '7px 16px',
                      backgroundColor: '#f59e0b',
                      color: '#ffffff',
                      border: 'none',
                      borderRadius: 7,
                      fontSize: 12,
                      fontWeight: 600,
                      fontFamily: 'Inter, sans-serif',
                      cursor: 'pointer',
                      flexShrink: 0,
                    }}
                  >
                    Download
                  </button>
                </div>
              )}

              {/* Result cards - YouTube gets thumbnail grid, others get list */}
              {platform === 'youtube' || results.some((r) => r.source === 'youtube') ? (
                <YouTubeGrid
                  results={results.filter((r) => r.source === 'youtube')}
                  downloading={downloading}
                  onDownload={(url) => setPrefillUrl(url)}
                />
              ) : null}

              {results.filter((r) => r.source !== 'youtube').map((r) => (
                <WebResultCard
                  key={r.id}
                  result={r}
                  downloading={downloading}
                  onDownload={(url) => {
                    if (isValidUrl(url)) setPrefillUrl(url)
                  }}
                />
              ))}
            </div>
          </div>
        )}
      </main>

      {prefillUrl && (
        <NewDownloadModal
          initialUrl={prefillUrl}
          onSubmit={async (payload) => {
            await createDownload(payload)
            setDownloadDone(payload.url)
            setTimeout(() => setDownloadDone(null), 3000)
          }}
          onClose={() => setPrefillUrl(null)}
        />
      )}
    </>
  )
}

interface YouTubeGridProps {
  results: SearchResult[]
  downloading: string | null
  onDownload: (url: string) => void
}

function YouTubeGrid({ results, downloading, onDownload }: YouTubeGridProps) {
  if (results.length === 0) return null
  return (
    <div
      style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))',
        gap: 16,
        marginBottom: 8,
      }}
    >
      {results.map((r) => (
        <YouTubeCard key={r.id} result={r} downloading={downloading} onDownload={onDownload} />
      ))}
    </div>
  )
}

function YouTubeCard({
  result,
  downloading,
  onDownload,
}: {
  result: SearchResult
  downloading: string | null
  onDownload: (url: string) => void
}) {
  const [imgErr, setImgErr] = useState(false)

  return (
    <div
      style={{
        backgroundColor: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: 10,
        overflow: 'hidden',
        boxShadow: '0 1px 6px rgba(0,0,0,0.06)',
      }}
    >
      {/* Thumbnail */}
      <div style={{ position: 'relative', width: '100%', paddingTop: '56.25%', backgroundColor: '#f1f5f9' }}>
        {result.thumbnail && !imgErr ? (
          <img
            src={result.thumbnail}
            alt={result.title}
            onError={() => setImgErr(true)}
            style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover' }}
          />
        ) : (
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <svg width="40" height="40" viewBox="0 0 24 24" fill="none">
              <path d="M22.54 6.42a2.78 2.78 0 0 0-1.95-1.96C18.88 4 12 4 12 4s-6.88 0-8.59.46A2.78 2.78 0 0 0 1.46 6.42 29 29 0 0 0 1 12a29 29 0 0 0 .46 5.58 2.78 2.78 0 0 0 1.95 1.96C5.12 20 12 20 12 20s6.88 0 8.59-.46a2.78 2.78 0 0 0 1.95-1.96A29 29 0 0 0 23 12a29 29 0 0 0-.46-5.58z" stroke="#e2e8f0" strokeWidth="1.5" />
              <path d="M9.75 15.02l5.75-3.02-5.75-3.02v6.04z" fill="#e2e8f0" />
            </svg>
          </div>
        )}
        {/* Platform badge */}
        <span
          style={{
            position: 'absolute',
            top: 6,
            left: 6,
            backgroundColor: 'rgba(220,38,38,0.9)',
            color: '#ffffff',
            fontSize: 9,
            fontWeight: 700,
            fontFamily: 'Inter, sans-serif',
            padding: '2px 6px',
            borderRadius: 4,
            letterSpacing: '0.5px',
          }}
        >
          YT
        </span>
        {/* Duration badge */}
        {result.duration && (
          <span
            style={{
              position: 'absolute',
              bottom: 6,
              right: 6,
              backgroundColor: 'rgba(0,0,0,0.75)',
              color: '#ffffff',
              fontSize: 10,
              fontFamily: '"JetBrains Mono", monospace',
              fontWeight: 600,
              padding: '2px 6px',
              borderRadius: 4,
            }}
          >
            {result.duration}
          </span>
        )}
      </div>

      {/* Card body */}
      <div style={{ padding: '10px 12px' }}>
        <p
          style={{
            color: '#0f172a',
            fontFamily: 'Inter, sans-serif',
            fontWeight: 600,
            fontSize: 12,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            display: '-webkit-box',
            WebkitLineClamp: 2,
            WebkitBoxOrient: 'vertical',
            marginBottom: 6,
            lineHeight: 1.4,
          }}
          title={result.title}
        >
          {result.title}
        </p>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
          {result.view_count ? (
            <span style={{ color: '#94a3b8', fontSize: 10, fontFamily: 'Inter, sans-serif' }}>
              {formatViews(result.view_count)}
            </span>
          ) : <span />}
          <button
            onClick={() => onDownload(result.url)}
            disabled={downloading === result.url}
            style={{
              padding: '4px 12px',
              backgroundColor: '#f59e0b',
              color: '#ffffff',
              border: 'none',
              borderRadius: 6,
              fontSize: 11,
              fontWeight: 600,
              fontFamily: 'Inter, sans-serif',
              cursor: downloading === result.url ? 'not-allowed' : 'pointer',
              opacity: downloading === result.url ? 0.6 : 1,
              flexShrink: 0,
            }}
          >
            {downloading === result.url ? '...' : 'Download'}
          </button>
        </div>
      </div>
    </div>
  )
}

function WebResultCard({
  result,
  downloading,
  onDownload,
}: {
  result: SearchResult
  downloading: string | null
  onDownload: (url: string) => void
}) {
  const isLocal = result.source === 'local' || result.source === 'Downloads'
  return (
    <div
      style={{
        backgroundColor: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: 10,
        padding: '14px 16px',
        display: 'flex',
        alignItems: 'center',
        gap: 12,
        boxShadow: '0 1px 4px rgba(0,0,0,0.05)',
      }}
    >
      <div
        style={{
          width: 36,
          height: 36,
          borderRadius: 8,
          backgroundColor: isLocal ? '#f0fdf4' : '#f1f5f9',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
        }}
      >
        {isLocal ? (
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path d="M8 1v9M4 7l4 4 4-4M2 13h12" stroke="#166534" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        ) : (
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <circle cx="7" cy="7" r="4.5" stroke="#94a3b8" strokeWidth="1.5" />
            <path d="M10.5 10.5l3 3" stroke="#94a3b8" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
        )}
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <p style={{ color: '#0f172a', fontSize: 13, fontWeight: 600, fontFamily: 'Inter, sans-serif', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', marginBottom: 2 }} title={result.title}>
          {result.title}
        </p>
        {result.snippet && (
          <p style={{ color: '#94a3b8', fontSize: 11, marginBottom: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{result.snippet}</p>
        )}
        <p style={{ color: '#cbd5e1', fontSize: 10, fontFamily: '"JetBrains Mono", monospace', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={result.url}>
          {result.url}
        </p>
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 4, flexShrink: 0 }}>
        <span
          style={{
            fontSize: 10,
            fontFamily: 'Inter, sans-serif',
            fontWeight: 600,
            padding: '2px 8px',
            borderRadius: 20,
            backgroundColor: isLocal ? 'rgba(16,185,129,0.1)' : '#f1f5f9',
            color: isLocal ? '#166534' : '#475569',
          }}
        >
          {result.source}
        </span>
        {isValidUrl(result.url) && !isLocal && (
          <button
            onClick={() => onDownload(result.url)}
            disabled={downloading === result.url}
            style={{
              padding: '3px 10px',
              backgroundColor: '#f59e0b',
              color: '#ffffff',
              border: 'none',
              borderRadius: 6,
              fontSize: 10,
              fontWeight: 600,
              cursor: downloading === result.url ? 'not-allowed' : 'pointer',
              opacity: downloading === result.url ? 0.6 : 1,
            }}
          >
            {downloading === result.url ? '...' : 'Download'}
          </button>
        )}
      </div>
    </div>
  )
}
