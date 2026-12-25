/**
 * FileDownloadsPage – paste any direct URL and download files directly via my-dl.
 */

import { FormEvent, useState } from 'react'
import { AtlasApiError, createDownload } from '../api/client'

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

export default function FileDownloadsPage() {
  const [url, setUrl] = useState('')
  const [focused, setFocused] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [toast, setToast] = useState<{ msg: string; ok: boolean } | null>(null)

  function showToast(msg: string, ok: boolean) {
    setToast({ msg, ok })
    setTimeout(() => setToast(null), 3500)
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const trimmed = url.trim()
    if (!trimmed) return
    setSubmitting(true)
    try {
      await createDownload({ url: trimmed })
      showToast('Download queued successfully.', true)
      setUrl('')
    } catch (err) {
      showToast(err instanceof AtlasApiError ? err.message : 'Download failed', false)
    } finally {
      setSubmitting(false)
    }
  }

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
        <h1 style={{ color: '#e2e8f0', fontFamily: 'Inter, sans-serif', fontWeight: 800, fontSize: 20 }}>
          File Downloads
        </h1>
      </header>

      <main
        style={{
          paddingTop: 80,
          paddingBottom: 60,
          paddingLeft: 24,
          paddingRight: 24,
          minHeight: '100vh',
        }}
      >
        {/* Toast */}
        {toast && (
          <div
            style={{
              backgroundColor: toast.ok ? 'rgba(52,211,153,0.1)' : 'rgba(239,68,68,0.1)',
              border: `1px solid ${toast.ok ? 'rgba(52,211,153,0.3)' : 'rgba(239,68,68,0.3)'}`,
              borderRadius: 8,
              padding: '8px 14px',
              color: toast.ok ? '#6ee7b7' : '#fca5a5',
              fontSize: 12,
              marginBottom: 20,
            }}
          >
            {toast.msg}
          </div>
        )}

        {/* URL input card */}
        <div
          style={{
            backgroundColor: '#13131f',
            border: '1px solid #1e1b4b',
            borderRadius: 16,
            padding: '24px',
            marginBottom: 24,
          }}
        >
          <h2 style={{ color: '#e2e8f0', fontFamily: 'Inter, sans-serif', fontWeight: 700, fontSize: 15, marginBottom: 6 }}>
            Paste a direct file link
          </h2>
          <p style={{ color: '#6d6d8a', fontSize: 13, marginBottom: 16 }}>
            my-dl can download any file directly from a URL. Paste the link below and hit Download.
          </p>
          <form onSubmit={handleSubmit} style={{ display: 'flex', gap: 10 }}>
            <div
              style={{
                flex: 1,
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                backgroundColor: '#0c0c18',
                border: `2px solid ${focused ? '#7c3aed' : '#1e1b4b'}`,
                borderRadius: 9999,
                padding: '0 16px',
                minHeight: 46,
                boxShadow: focused ? '0 0 0 2px rgba(124,58,237,0.3)' : 'none',
                transition: 'border-color 0.15s, box-shadow 0.15s',
              }}
            >
              <svg width="14" height="14" viewBox="0 0 16 16" fill="none" style={{ flexShrink: 0 }}>
                <path d="M6.5 2.5l-4 4a3.536 3.536 0 005 5l1-1" stroke="#6d6d8a" strokeWidth="1.5" strokeLinecap="round" />
                <path d="M9.5 13.5l4-4a3.536 3.536 0 00-5-5l-1 1" stroke="#6d6d8a" strokeWidth="1.5" strokeLinecap="round" />
                <line x1="6" y1="10" x2="10" y2="6" stroke="#6d6d8a" strokeWidth="1.5" strokeLinecap="round" />
              </svg>
              <input
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                onFocus={() => setFocused(true)}
                onBlur={() => setFocused(false)}
                placeholder="https://example.com/file.zip"
                style={{
                  flex: 1,
                  background: 'none',
                  border: 'none',
                  outline: 'none',
                  fontSize: 14,
                  color: '#e2e8f0',
                  fontFamily: 'Inter, sans-serif',
                  padding: '10px 0',
                }}
              />
              {url && (
                <button
                  type="button"
                  onClick={() => setUrl('')}
                  style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#6d6d8a', fontSize: 18, lineHeight: 1, padding: 0 }}
                >
                  &times;
                </button>
              )}
            </div>
            <button
              type="submit"
              disabled={submitting || !url.trim()}
              style={{
                padding: '0 24px',
                height: 46,
                background: submitting || !url.trim()
                  ? '#1e1b4b'
                  : 'linear-gradient(135deg, #7c3aed 0%, #4f46e5 100%)',
                color: submitting || !url.trim() ? '#4a4a6a' : '#ffffff',
                border: 'none',
                borderRadius: 9999,
                fontSize: 13,
                fontWeight: 600,
                fontFamily: 'Inter, sans-serif',
                cursor: submitting || !url.trim() ? 'not-allowed' : 'pointer',
                flexShrink: 0,
                transition: 'background 0.15s',
              }}
            >
              {submitting ? 'Queueing...' : 'Download'}
            </button>
          </form>
        </div>

        {/* Supported file types card */}
        <div
          style={{
            backgroundColor: '#13131f',
            border: '1px solid #1e1b4b',
            borderRadius: 16,
            padding: '24px',
          }}
        >
          <h2 style={{ color: '#e2e8f0', fontFamily: 'Inter, sans-serif', fontWeight: 700, fontSize: 15, marginBottom: 6 }}>
            Supported file types
          </h2>
          <p style={{ color: '#6d6d8a', fontSize: 13, marginBottom: 20 }}>
            my-dl can download these file types directly from any URL:
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
            {FILE_TYPES.map((ft) => (
              <div
                key={ft.ext}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  padding: '8px 14px',
                  borderRadius: 8,
                  backgroundColor: '#0c0c18',
                  border: '1px solid #1e1b4b',
                }}
              >
                <div
                  style={{
                    width: 22,
                    height: 22,
                    borderRadius: 4,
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
                <span style={{ color: '#e2e8f0', fontSize: 13, fontFamily: 'Inter, sans-serif', fontWeight: 500 }}>
                  {ft.ext}
                </span>
              </div>
            ))}
          </div>
          <p style={{ color: '#4a4a6a', fontSize: 11, marginTop: 20 }}>
            Not limited to this list. Any direct file URL works. For video and audio from streaming sites, use Search Hub.
          </p>
        </div>
      </main>
    </>
  )
}
