import { FormEvent, useState } from 'react'
import { AtlasApiError, createDownload, listDownloads, searchContent, DownloadItem } from '../api/client'
import StatusBar from '../components/StatusBar'

type SearchResult = {
  id: string
  title: string
  url: string
  source: string
  snippet: string
}

/** Build results from local downloads that match the query. */
function matchDownloads(downloads: DownloadItem[], query: string): SearchResult[] {
  if (!query.trim()) return []
  const q = query.toLowerCase()
  return downloads
    .filter(
      (d) =>
        d.filename.toLowerCase().includes(q) ||
        d.url.toLowerCase().includes(q),
    )
    .map((d) => ({
      id: d.download_id,
      title: d.filename,
      url: d.url,
      source: 'Downloads',
      snippet: `Status: ${d.status} · ${formatBytes(d.received_bytes)} received`,
    }))
}

function formatBytes(bytes: number): string {
  if (bytes >= 1_073_741_824) return `${(bytes / 1_073_741_824).toFixed(1)} GB`
  if (bytes >= 1_048_576) return `${(bytes / 1_048_576).toFixed(1)} MB`
  if (bytes >= 1_024) return `${(bytes / 1_024).toFixed(1)} KB`
  return `${bytes} B`
}

function isValidUrl(s: string): boolean {
  try {
    const u = new URL(s)
    return u.protocol === 'http:' || u.protocol === 'https:'
  } catch {
    return false
  }
}

export default function SearchPage() {
  const [query, setQuery] = useState('')
  const [submitted, setSubmitted] = useState('')
  const [downloads, setDownloads] = useState<DownloadItem[]>([])
  const [agentResults, setAgentResults] = useState<SearchResult[]>([])
  const [loadedDownloads, setLoadedDownloads] = useState(false)
  const [downloading, setDownloading] = useState<string | null>(null)
  const [downloadDone, setDownloadDone] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [focused, setFocused] = useState(false)
  const [searching, setSearching] = useState(false)

  async function handleSearch(e: FormEvent) {
    e.preventDefault()
    if (!query.trim()) return
    setError(null)
    const q = query.trim()
    setSubmitted(q)
    setSearching(true)

    // Always load local downloads (cheap, cached after first call).
    if (!loadedDownloads) {
      try {
        const dl = await listDownloads()
        setDownloads(dl)
        setLoadedDownloads(true)
      } catch {
        setDownloads([])
        setLoadedDownloads(true)
      }
    }

    // Agent-backed search (DuckDuckGo + local index via SearchAgent).
    try {
      const resp = await searchContent(q)
      setAgentResults(
        resp.results.map((r, i) => ({
          id: `agent-${i}`,
          title: String(r.title ?? r.url ?? ''),
          url: String(r.url ?? ''),
          source: String(r.source ?? 'web'),
          snippet: String(r.snippet ?? ''),
        })),
      )
    } catch {
      // Non-fatal: local results still shown.
      setAgentResults([])
    } finally {
      setSearching(false)
    }
  }

  async function handleDownload(url: string) {
    setDownloading(url)
    setError(null)
    try {
      await createDownload({ url, priority: 'normal' })
      setDownloadDone(url)
      setTimeout(() => setDownloadDone(null), 3000)
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Download failed')
    } finally {
      setDownloading(null)
    }
  }

  const localResults = matchDownloads(downloads, submitted)
  const isUrl = isValidUrl(submitted)
  // Merge: local downloads first, then agent results, deduplicating by URL.
  const seenUrls = new Set<string>()
  const results: SearchResult[] = []
  for (const r of [...localResults, ...agentResults]) {
    if (!seenUrls.has(r.url)) {
      seenUrls.add(r.url)
      results.push(r)
    }
  }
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

        {/* Main search form */}
        <form
          onSubmit={handleSearch}
          style={{ flex: 1, maxWidth: 560, display: 'flex', gap: 8 }}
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
              placeholder="Search downloads or paste a URL to download…"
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
                onClick={() => { setQuery(''); setSubmitted('') }}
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
            {searching ? 'Searching…' : 'Search'}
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

        {/* Empty state before first search */}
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
              Search your downloads &amp; the web
            </p>
            <p style={{ color: '#94a3b8', fontSize: 14, maxWidth: 400 }}>
              Type a filename or keyword to find past downloads and web results, or paste any URL to queue it for download.
            </p>
          </div>
        )}

        {/* Searching spinner */}
        {submitted && searching && (
          <div style={{ paddingTop: 20, color: '#94a3b8', fontSize: 13 }}>Searching…</div>
        )}

        {/* No results */}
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
              {/* Direct URL download card */}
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
                    <p
                      style={{
                        color: '#b45309',
                        fontSize: 11,
                        fontWeight: 600,
                        fontFamily: 'Inter, sans-serif',
                        letterSpacing: '1px',
                        textTransform: 'uppercase',
                        marginBottom: 4,
                      }}
                    >
                      Direct Download
                    </p>
                    <p
                      style={{
                        color: '#0f172a',
                        fontSize: 13,
                        fontFamily: '"JetBrains Mono", monospace',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                      title={submitted}
                    >
                      {submitted}
                    </p>
                  </div>
                  <button
                    onClick={() => handleDownload(submitted)}
                    disabled={downloading === submitted || downloadDone === submitted}
                    style={{
                      padding: '7px 16px',
                      backgroundColor: downloading === submitted ? '#fde68a' : '#f59e0b',
                      color: '#ffffff',
                      border: 'none',
                      borderRadius: 7,
                      fontSize: 12,
                      fontWeight: 600,
                      fontFamily: 'Inter, sans-serif',
                      cursor: downloading === submitted ? 'not-allowed' : 'pointer',
                      flexShrink: 0,
                      transition: 'background-color 0.15s',
                    }}
                  >
                    {downloading === submitted ? 'Queuing…' : downloadDone === submitted ? 'Queued' : 'Download'}
                  </button>
                </div>
              )}

              {/* Search results */}
              {results.map((r) => (
                <div
                  key={r.id}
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
                      backgroundColor: r.source === 'local' ? '#f0fdf4' : '#f1f5f9',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      flexShrink: 0,
                    }}
                  >
                    {r.source === 'local' ? (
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
                    <p
                      style={{
                        color: '#0f172a',
                        fontSize: 13,
                        fontWeight: 600,
                        fontFamily: 'Inter, sans-serif',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                        marginBottom: 2,
                      }}
                      title={r.title}
                    >
                      {r.title}
                    </p>
                    {r.snippet && (
                      <p style={{ color: '#94a3b8', fontSize: 11, marginBottom: 2 }}>{r.snippet}</p>
                    )}
                    <p
                      style={{
                        color: '#cbd5e1',
                        fontSize: 10,
                        fontFamily: '"JetBrains Mono", monospace',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                      title={r.url}
                    >
                      {r.url}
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
                        backgroundColor: r.source === 'local' ? 'rgba(16,185,129,0.1)' : '#f1f5f9',
                        color: r.source === 'local' ? '#166534' : '#475569',
                      }}
                    >
                      {r.source}
                    </span>
                    {isValidUrl(r.url) && r.source !== 'Downloads' && (
                      <button
                        onClick={() => handleDownload(r.url)}
                        disabled={downloading === r.url}
                        style={{
                          padding: '3px 10px',
                          backgroundColor: '#f59e0b',
                          color: '#ffffff',
                          border: 'none',
                          borderRadius: 6,
                          fontSize: 10,
                          fontWeight: 600,
                          cursor: downloading === r.url ? 'not-allowed' : 'pointer',
                          opacity: downloading === r.url ? 0.6 : 1,
                        }}
                      >
                        {downloading === r.url ? '…' : 'Download'}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>

      <StatusBar downloads={[]} version="" />
    </>
  )
}
