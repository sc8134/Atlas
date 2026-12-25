/**
 * MediaInspectModal – shows format details for a media URL and lets the user
 * choose a format to download.
 */

import { useEffect, useState } from 'react'
import { createDownload, inspectUrl } from '../api/client'
import type { FormatInfo, MediaInspectResult } from '../api/client'

interface MediaInspectModalProps {
  url: string
  initialData?: MediaInspectResult
  onClose: () => void
  onDownload: (url: string, formatId: string) => void
}

function formatDuration(seconds: number | null): string {
  if (seconds === null || seconds <= 0) return ''
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = seconds % 60
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  }
  return `${m}:${String(s).padStart(2, '0')}`
}

function formatFilesize(bytes: number | null): string {
  if (!bytes) return ''
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`
  if (bytes >= 1_000) return `${(bytes / 1_000).toFixed(0)} KB`
  return `${bytes} B`
}

function FormatRow({
  fmt,
  selected,
  onSelect,
}: {
  fmt: FormatInfo
  selected: boolean
  onSelect: () => void
}) {
  return (
    <div
      role="radio"
      aria-checked={selected}
      tabIndex={0}
      onClick={onSelect}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') onSelect() }}
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '8px 12px',
        borderRadius: 6,
        border: selected ? '1px solid #7c3aed' : '1px solid #1e1b4b',
        backgroundColor: selected ? 'rgba(124,58,237,0.15)' : '#0c0c18',
        cursor: 'pointer',
        marginBottom: 4,
        transition: 'background-color 0.1s, border-color 0.1s',
      }}
    >
      <div>
        <span
          style={{
            color: selected ? '#c4b5fd' : '#e2e8f0',
            fontFamily: 'Inter, sans-serif',
            fontWeight: 600,
            fontSize: 12,
            marginRight: 8,
          }}
        >
          {fmt.label}
        </span>
        <span style={{ color: '#6d6d8a', fontSize: 11 }}>
          {[fmt.vcodec, fmt.acodec].filter(Boolean).join(' / ')}
          {fmt.tbr_kbps ? ` · ${Math.round(fmt.tbr_kbps)} kbps` : ''}
        </span>
      </div>
      <span style={{ color: '#4a4a6a', fontSize: 11, fontFamily: '"JetBrains Mono", monospace' }}>
        {formatFilesize(fmt.filesize_approx)}
      </span>
    </div>
  )
}

export default function MediaInspectModal({
  url,
  initialData,
  onClose,
  onDownload,
}: MediaInspectModalProps) {
  const [data, setData] = useState<MediaInspectResult | null>(initialData ?? null)
  const [loading, setLoading] = useState(!initialData)
  const [error, setError] = useState<string | null>(null)
  const [selectedFormatId, setSelectedFormatId] = useState<string | null>(null)
  const [downloadSuccess, setDownloadSuccess] = useState<string | null>(null)
  const [downloading, setDownloading] = useState(false)

  // Fetch data if not provided
  useEffect(() => {
    if (initialData) return
    setLoading(true)
    inspectUrl(url)
      .then((result) => {
        setData(result)
        const pre = result.best_combined ?? result.best_video
        if (pre) setSelectedFormatId(pre.format_id)
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Inspect failed'))
      .finally(() => setLoading(false))
  }, [url, initialData])

  // Pre-select format when data arrives
  useEffect(() => {
    if (!data || selectedFormatId) return
    const pre = data.best_combined ?? data.best_video
    if (pre) setSelectedFormatId(pre.format_id)
  }, [data, selectedFormatId])

  // Escape key closes modal
  useEffect(() => {
    function handleKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [onClose])

  async function handleDownload() {
    if (!selectedFormatId) return
    setDownloading(true)
    try {
      onDownload(url, selectedFormatId)
      const item = await createDownload({ url, format_option: selectedFormatId })
      setDownloadSuccess(item.download_id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Download failed')
    } finally {
      setDownloading(false)
    }
  }

  const videoFormats = data?.formats.filter((f) => f.is_video) ?? []
  const audioFormats = data?.formats.filter((f) => f.is_audio && !f.is_video) ?? []

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        backgroundColor: 'rgba(0,0,0,0.6)',
        zIndex: 100,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 16,
      }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
    >
      <div
        style={{
          backgroundColor: '#13131f',
          border: '1px solid #1e1b4b',
          borderRadius: 16,
          padding: 24,
          maxWidth: 680,
          width: '100%',
          maxHeight: '90vh',
          overflowY: 'auto',
          boxShadow: '0 20px 60px rgba(0,0,0,0.6)',
        }}
      >
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 16 }}>
          <h2 style={{ color: '#e2e8f0', fontFamily: 'Inter, sans-serif', fontWeight: 700, fontSize: 16, margin: 0 }}>
            Inspect Media
          </h2>
          <button
            type="button"
            onClick={onClose}
            style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#4a4a6a', fontSize: 20, lineHeight: 1, padding: 0 }}
          >
            &times;
          </button>
        </div>

        {loading && (
          <div style={{ textAlign: 'center', padding: '40px 0', color: '#4a4a6a', fontSize: 14 }}>
            Inspecting...
          </div>
        )}

        {error && !loading && (
          <div
            style={{
              backgroundColor: 'rgba(239,68,68,0.1)',
              border: '1px solid rgba(239,68,68,0.3)',
              borderRadius: 8,
              padding: '12px 16px',
              color: '#fca5a5',
              fontSize: 13,
            }}
          >
            {error}
          </div>
        )}

        {data && !loading && (
          <>
            {/* Thumbnail + meta */}
            {data.thumbnail_url && (
              <img
                src={data.thumbnail_url}
                alt={data.title}
                style={{
                  width: '100%',
                  maxHeight: 200,
                  objectFit: 'cover',
                  borderRadius: 8,
                  marginBottom: 12,
                }}
              />
            )}

            <p style={{ color: '#e2e8f0', fontFamily: 'Inter, sans-serif', fontWeight: 700, fontSize: 15, marginBottom: 4 }}>
              {data.title}
            </p>

            <div style={{ display: 'flex', gap: 16, marginBottom: 8, flexWrap: 'wrap' }}>
              {data.uploader && (
                <span style={{ color: '#6d6d8a', fontSize: 12 }}>
                  {data.uploader}
                </span>
              )}
              {data.duration_seconds && (
                <span style={{ color: '#4a4a6a', fontSize: 12, fontFamily: '"JetBrains Mono", monospace' }}>
                  {formatDuration(data.duration_seconds)}
                </span>
              )}
            </div>

            {data.description && (
              <p
                style={{
                  color: '#6d6d8a',
                  fontSize: 12,
                  lineHeight: 1.5,
                  overflow: 'hidden',
                  display: '-webkit-box',
                  WebkitLineClamp: 3,
                  WebkitBoxOrient: 'vertical',
                  marginBottom: 16,
                }}
              >
                {data.description}
              </p>
            )}

            {/* Format selector */}
            {videoFormats.length > 0 && (
              <div style={{ marginBottom: 12 }}>
                <p style={{
                  color: '#4a4a6a',
                  fontSize: 10,
                  fontFamily: 'Inter, sans-serif',
                  fontWeight: 600,
                  letterSpacing: '1.5px',
                  textTransform: 'uppercase',
                  marginBottom: 6,
                }}>
                  Video Formats
                </p>
                {videoFormats.map((fmt) => (
                  <FormatRow
                    key={fmt.format_id}
                    fmt={fmt}
                    selected={selectedFormatId === fmt.format_id}
                    onSelect={() => setSelectedFormatId(fmt.format_id)}
                  />
                ))}
              </div>
            )}

            {audioFormats.length > 0 && (
              <div style={{ marginBottom: 16 }}>
                <p style={{
                  color: '#4a4a6a',
                  fontSize: 10,
                  fontFamily: 'Inter, sans-serif',
                  fontWeight: 600,
                  letterSpacing: '1.5px',
                  textTransform: 'uppercase',
                  marginBottom: 6,
                }}>
                  Audio Formats
                </p>
                {audioFormats.map((fmt) => (
                  <FormatRow
                    key={fmt.format_id}
                    fmt={fmt}
                    selected={selectedFormatId === fmt.format_id}
                    onSelect={() => setSelectedFormatId(fmt.format_id)}
                  />
                ))}
              </div>
            )}

            {data.formats.length === 0 && (
              <p style={{ color: '#4a4a6a', fontSize: 13, marginBottom: 16 }}>
                No downloadable formats found.
              </p>
            )}

            {/* Success banner */}
            {downloadSuccess && (
              <div
                style={{
                  backgroundColor: 'rgba(16,185,129,0.1)',
                  border: '1px solid rgba(16,185,129,0.3)',
                  borderRadius: 8,
                  padding: '8px 14px',
                  color: '#6ee7b7',
                  fontSize: 12,
                  marginBottom: 12,
                }}
              >
                Download queued (ID: {downloadSuccess})
              </div>
            )}

            {/* Download button */}
            <button
              type="button"
              disabled={!selectedFormatId || downloading}
              onClick={handleDownload}
              style={{
                width: '100%',
                padding: '12px 0',
                background: !selectedFormatId || downloading
                  ? undefined
                  : 'linear-gradient(135deg,#f59e0b,#d97706)',
                backgroundColor: !selectedFormatId || downloading ? '#1e1b4b' : undefined,
                color: !selectedFormatId || downloading ? '#4a4a6a' : '#ffffff',
                border: 'none',
                borderRadius: 8,
                fontSize: 14,
                fontWeight: 600,
                fontFamily: 'Inter, sans-serif',
                cursor: !selectedFormatId || downloading ? 'not-allowed' : 'pointer',
                transition: 'background 0.15s',
              }}
            >
              {downloading ? 'Queueing...' : 'Download Selected Format'}
            </button>
          </>
        )}
      </div>
    </div>
  )
}
