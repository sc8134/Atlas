import { useCallback, useEffect, useState } from 'react'
import {
  AtlasApiError,
  MediaItem,
  deleteMediaItem,
  listMedia,
  mediaStreamUrl,
  mediaThumbnailUrl,
  requestConversion,
  scanMedia,
} from '../api/client'
import TopBar from '../components/TopBar'
import StatusBar from '../components/StatusBar'
import TaskProgressOverlay from '../components/TaskProgressOverlay'

type MediaFilter = '' | 'video' | 'audio' | 'image' | 'document' | 'archive' | 'other'

const FILTER_TABS: { label: string; value: MediaFilter }[] = [
  { label: 'All', value: '' },
  { label: 'Videos', value: 'video' },
  { label: 'Audio', value: 'audio' },
  { label: 'Images', value: 'image' },
  { label: 'Documents', value: 'document' },
  { label: 'Archives', value: 'archive' },
]

function formatFileSize(bytes: number): string {
  if (bytes >= 1_073_741_824) return `${(bytes / 1_073_741_824).toFixed(1)} GB`
  if (bytes >= 1_048_576) return `${(bytes / 1_048_576).toFixed(1)} MB`
  if (bytes >= 1_024) return `${(bytes / 1_024).toFixed(1)} KB`
  return `${bytes} B`
}

function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  return `${m}:${String(s).padStart(2, '0')}`
}

interface PlaceholderIconProps {
  type: MediaItem['media_type']
  size?: number
}

function PlaceholderIcon({ type, size = 40 }: PlaceholderIconProps) {
  const color = '#94a3b8'
  if (type === 'video') {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none">
        <rect x="1" y="4" width="15" height="14" rx="2" stroke={color} strokeWidth="1.5" />
        <path d="M16 9l5-3v10l-5-3V9z" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
      </svg>
    )
  }
  if (type === 'audio') {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none">
        <path d="M9 19H6a2 2 0 01-2-2v-1a2 2 0 012-2h3V6l8-2v10" stroke={color} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="17" cy="16" r="2" stroke={color} strokeWidth="1.5" />
        <circle cx="7" cy="17" r="2" stroke={color} strokeWidth="1.5" />
      </svg>
    )
  }
  if (type === 'image') {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none">
        <rect x="3" y="3" width="18" height="18" rx="2" stroke={color} strokeWidth="1.5" />
        <circle cx="8.5" cy="8.5" r="1.5" stroke={color} strokeWidth="1.5" />
        <path d="M21 15l-5-5L5 21" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
      </svg>
    )
  }
  if (type === 'document') {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none">
        <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6z" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
        <path d="M14 2v6h6M16 13H8M16 17H8M10 9H8" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
      </svg>
    )
  }
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <path d="M21 10H3M21 6H3M21 14H3M21 18H3" stroke={color} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

const VIDEO_FORMATS = ['mp4', 'mkv', 'webm']
const AUDIO_FORMATS = ['mp3', 'aac', 'flac', 'wav']
const VIDEO_RESOLUTIONS = ['720p', '1080p', '4k']

interface ConvertModalProps {
  item: MediaItem
  onDone: (jobId: string) => void
  onClose: () => void
}

function ConvertModal({ item, onDone, onClose }: ConvertModalProps) {
  const isVideo = item.media_type === 'video'
  const formats = isVideo ? [...VIDEO_FORMATS, ...AUDIO_FORMATS] : AUDIO_FORMATS
  const [format, setFormat] = useState(isVideo ? 'mp4' : 'mp3')
  const [resolution, setResolution] = useState('1080p')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [jobProgress, setJobProgress] = useState<number | null>(null)

  async function handleConvert() {
    setLoading(true)
    setError(null)
    setJobProgress(0)
    try {
      const payload: { target_format: string; target_resolution?: string } = { target_format: format }
      if (isVideo && VIDEO_FORMATS.includes(format)) {
        payload.target_resolution = resolution
      }
      const res = await requestConversion(item.id, payload)
      setJobProgress(100)
      setTimeout(() => { onDone(res.job_id); onClose() }, 600)
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Conversion request failed')
      setLoading(false)
      setJobProgress(null)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center"
      style={{ backgroundColor: 'rgba(15,23,42,0.6)', backdropFilter: 'blur(8px)' }}
      onClick={onClose}
    >
      <div
        style={{
          backgroundColor: '#ffffff',
          border: '1px solid #e2e8f0',
          borderRadius: 16,
          boxShadow: '0 20px 60px rgba(0,0,0,0.15)',
          padding: 28,
          width: '100%',
          maxWidth: 420,
          margin: '0 16px',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 }}>
          <h2 style={{ color: '#0f172a', fontFamily: 'Inter, sans-serif', fontWeight: 800, fontSize: 17, margin: 0 }}>
            Convert File
          </h2>
          <button
            onClick={onClose}
            style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#94a3b8', fontSize: 20, lineHeight: 1, padding: '0 4px' }}
            aria-label="Close"
          >
            &times;
          </button>
        </div>

        <p style={{ color: '#94a3b8', fontSize: 12, marginBottom: 20, fontFamily: 'Inter, sans-serif', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {item.filename}
        </p>

        <div style={{ marginBottom: 18 }}>
          <p style={{ color: '#64748b', fontSize: 10, letterSpacing: '1.5px', fontWeight: 600, marginBottom: 10, fontFamily: 'Inter, sans-serif', textTransform: 'uppercase' }}>
            Format
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {formats.map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => setFormat(f)}
                style={{
                  padding: '6px 14px',
                  borderRadius: 20,
                  fontSize: 12,
                  fontFamily: 'Inter, sans-serif',
                  fontWeight: format === f ? 700 : 400,
                  border: `1px solid ${format === f ? '#f59e0b' : '#e2e8f0'}`,
                  backgroundColor: format === f ? 'rgba(245,158,11,0.1)' : '#f8fafc',
                  color: format === f ? '#b45309' : '#64748b',
                  cursor: 'pointer',
                  transition: 'all 0.15s',
                }}
              >
                {f.toUpperCase()}
              </button>
            ))}
          </div>
        </div>

        {isVideo && VIDEO_FORMATS.includes(format) && (
          <div style={{ marginBottom: 18 }}>
            <p style={{ color: '#64748b', fontSize: 10, letterSpacing: '1.5px', fontWeight: 600, marginBottom: 10, fontFamily: 'Inter, sans-serif', textTransform: 'uppercase' }}>
              Resolution
            </p>
            <div style={{ display: 'flex', gap: 8 }}>
              {VIDEO_RESOLUTIONS.map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => setResolution(r)}
                  style={{
                    padding: '6px 14px',
                    borderRadius: 20,
                    fontSize: 12,
                    fontFamily: 'Inter, sans-serif',
                    fontWeight: resolution === r ? 700 : 400,
                    border: `1px solid ${resolution === r ? '#f59e0b' : '#e2e8f0'}`,
                    backgroundColor: resolution === r ? 'rgba(245,158,11,0.1)' : '#f8fafc',
                    color: resolution === r ? '#b45309' : '#64748b',
                    cursor: 'pointer',
                    transition: 'all 0.15s',
                  }}
                >
                  {r}
                </button>
              ))}
            </div>
          </div>
        )}

        {jobProgress !== null && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ height: 4, borderRadius: 2, backgroundColor: '#f1f5f9', overflow: 'hidden' }}>
              <div
                style={{
                  height: '100%',
                  borderRadius: 2,
                  backgroundColor: '#f59e0b',
                  width: `${jobProgress}%`,
                  transition: 'width 0.4s ease',
                }}
              />
            </div>
            <p style={{ color: '#94a3b8', fontSize: 10, marginTop: 4, fontFamily: 'Inter, sans-serif' }}>
              {jobProgress < 100 ? 'Queuing...' : 'Queued!'}
            </p>
          </div>
        )}

        {error && (
          <p style={{ color: '#dc2626', fontSize: 12, marginBottom: 12, fontFamily: 'Inter, sans-serif' }}>{error}</p>
        )}

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
          <button
            type="button"
            onClick={onClose}
            style={{
              padding: '8px 18px',
              borderRadius: 8,
              border: '1px solid #e2e8f0',
              backgroundColor: '#f8fafc',
              color: '#64748b',
              fontSize: 13,
              fontFamily: 'Inter, sans-serif',
              cursor: 'pointer',
            }}
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={handleConvert}
            disabled={loading}
            style={{
              padding: '8px 20px',
              borderRadius: 8,
              border: 'none',
              backgroundColor: loading ? '#fde68a' : '#f59e0b',
              color: '#ffffff',
              fontSize: 13,
              fontWeight: 700,
              fontFamily: 'Inter, sans-serif',
              cursor: loading ? 'not-allowed' : 'pointer',
              opacity: loading ? 0.8 : 1,
            }}
          >
            {loading ? 'Converting...' : 'Convert'}
          </button>
        </div>
      </div>
    </div>
  )
}

interface MediaPlayerModalProps {
  item: MediaItem
  onClose: () => void
}

function MediaPlayerModal({ item, onClose }: MediaPlayerModalProps) {
  const isVideo = item.media_type === 'video'
  const isAudio = item.media_type === 'audio'

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center"
      style={{ backgroundColor: 'rgba(0,0,0,0.6)' }}
      onClick={onClose}
    >
      <div
        style={{
          backgroundColor: '#ffffff',
          borderRadius: 12,
          overflow: 'hidden',
          boxShadow: '0 24px 64px rgba(0,0,0,0.3)',
          maxWidth: '90vw',
          maxHeight: '90vh',
          width: isVideo ? 800 : 480,
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal header */}
        <div
          style={{
            padding: '14px 16px',
            borderBottom: '1px solid #e2e8f0',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            backgroundColor: '#f8fafc',
          }}
        >
          <span
            style={{
              color: '#0f172a',
              fontFamily: 'Inter, sans-serif',
              fontWeight: 600,
              fontSize: 14,
              maxWidth: '90%',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}
          >
            {item.filename}
          </span>
          <button
            onClick={onClose}
            style={{
              background: 'none',
              border: 'none',
              cursor: 'pointer',
              color: '#64748b',
              fontSize: 20,
              lineHeight: 1,
              padding: '0 4px',
            }}
            aria-label="Close"
          >
            &times;
          </button>
        </div>

        {/* Player */}
        <div style={{ padding: isVideo ? 0 : 24, backgroundColor: '#000' }}>
          {isVideo && (
            <video
              controls
              autoPlay
              crossOrigin="anonymous"
              style={{ width: '100%', maxHeight: '70vh', display: 'block' }}
              src={mediaStreamUrl(item.id)}
            >
              Your browser does not support the video element.
            </video>
          )}
          {isAudio && (
            <div style={{ padding: 32, backgroundColor: '#1e293b' }}>
              <div style={{ display: 'flex', justifyContent: 'center', marginBottom: 20 }}>
                <PlaceholderIcon type="audio" size={64} />
              </div>
              <audio
                controls
                autoPlay
                style={{ width: '100%' }}
                src={mediaStreamUrl(item.id)}
              >
                Your browser does not support the audio element.
              </audio>
            </div>
          )}
          {!isVideo && !isAudio && (
            <div style={{ padding: 32, backgroundColor: '#f8fafc' }}>
              <div style={{ display: 'flex', justifyContent: 'center', marginBottom: 16 }}>
                <PlaceholderIcon type={item.media_type} size={56} />
              </div>
              <p style={{ color: '#64748b', fontSize: 13, textAlign: 'center', marginBottom: 8 }}>
                {item.filename}
              </p>
              <p style={{ color: '#94a3b8', fontSize: 12, textAlign: 'center' }}>
                {formatFileSize(item.file_size_bytes)}
              </p>
            </div>
          )}
        </div>

        {/* Meta footer */}
        <div
          style={{
            padding: '12px 16px',
            borderTop: '1px solid #e2e8f0',
            display: 'flex',
            flexWrap: 'wrap',
            gap: 12,
            backgroundColor: '#f8fafc',
          }}
        >
          <MetaPill label="Size" value={formatFileSize(item.file_size_bytes)} />
          {item.duration_seconds != null && (
            <MetaPill label="Duration" value={formatDuration(item.duration_seconds)} />
          )}
          {item.codec && <MetaPill label="Codec" value={item.codec} />}
          {item.resolution && <MetaPill label="Resolution" value={item.resolution} />}
          {item.bitrate_kbps && <MetaPill label="Bitrate" value={`${item.bitrate_kbps} kbps`} />}
        </div>
      </div>
    </div>
  )
}

function MetaPill({ label, value }: { label: string; value: string }) {
  return (
    <span
      style={{
        backgroundColor: '#f1f5f9',
        border: '1px solid #e2e8f0',
        borderRadius: 20,
        padding: '2px 10px',
        fontSize: 11,
        color: '#475569',
        fontFamily: 'Inter, sans-serif',
      }}
    >
      <span style={{ color: '#94a3b8' }}>{label}: </span>
      {value}
    </span>
  )
}

interface MediaCardProps {
  item: MediaItem
  onPlay: (item: MediaItem) => void
  onDelete: (id: string) => void
  onConvertDone: (jobId: string) => void
}

function MediaCard({ item, onPlay, onDelete, onConvertDone }: MediaCardProps) {
  const [hovered, setHovered] = useState(false)
  const [showConvert, setShowConvert] = useState(false)
  const [imgError, setImgError] = useState(false)
  return (
    <div
      style={{
        backgroundColor: '#ffffff',
        border: `1px solid ${hovered ? '#f59e0b' : '#e2e8f0'}`,
        borderRadius: 10,
        overflow: 'hidden',
        boxShadow: hovered ? '0 4px 20px rgba(245,158,11,0.15)' : '0 1px 6px rgba(0,0,0,0.06)',
        transition: 'border-color 0.15s, box-shadow 0.15s',
        cursor: 'pointer',
        position: 'relative',
      }}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      {/* Thumbnail */}
      <div
        style={{
          position: 'relative',
          width: '100%',
          paddingTop: '56.25%',
          backgroundColor: '#f1f5f9',
          overflow: 'hidden',
        }}
        onClick={() => onPlay(item)}
      >
        {!imgError ? (
          <img
            src={mediaThumbnailUrl(item.id)}
            alt={item.filename}
            onError={() => setImgError(true)}
            style={{
              position: 'absolute',
              inset: 0,
              width: '100%',
              height: '100%',
              objectFit: 'cover',
            }}
          />
        ) : (
          <div
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: '#f1f5f9',
            }}
          >
            <PlaceholderIcon type={item.media_type} size={36} />
          </div>
        )}

        {/* Duration badge */}
        {item.duration_seconds != null && (
          <span
            style={{
              position: 'absolute',
              bottom: 6,
              left: 6,
              backgroundColor: 'rgba(0,0,0,0.7)',
              color: '#ffffff',
              fontSize: 10,
              fontFamily: '"JetBrains Mono", monospace',
              fontWeight: 600,
              padding: '2px 6px',
              borderRadius: 4,
            }}
          >
            {formatDuration(item.duration_seconds)}
          </span>
        )}

        {/* Play overlay on hover */}
        {hovered && (item.media_type === 'video' || item.media_type === 'audio') && (
          <div
            style={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: 'rgba(0,0,0,0.3)',
            }}
          >
            <div
              style={{
                width: 40,
                height: 40,
                backgroundColor: 'rgba(245,158,11,0.9)',
                borderRadius: '50%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                <path d="M5 3l9 5-9 5V3z" fill="#ffffff" />
              </svg>
            </div>
          </div>
        )}
      </div>

      {/* Card body */}
      <div style={{ padding: '10px 12px' }}>
        <p
          style={{
            color: '#0f172a',
            fontFamily: 'Inter, sans-serif',
            fontWeight: 500,
            fontSize: 12,
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
            marginBottom: 4,
          }}
          title={item.filename}
        >
          {item.filename}
        </p>

        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          {/* Codec / resolution badge */}
          {(item.codec || item.resolution) && (
            <span
              style={{
                backgroundColor: '#f1f5f9',
                color: '#475569',
                fontSize: 9,
                fontFamily: 'Inter, sans-serif',
                fontWeight: 600,
                letterSpacing: '0.5px',
                padding: '2px 6px',
                borderRadius: 4,
                textTransform: 'uppercase',
              }}
            >
              {item.resolution || item.codec}
            </span>
          )}
          <span style={{ color: '#94a3b8', fontSize: 10, marginLeft: 'auto' }}>
            {formatFileSize(item.file_size_bytes)}
          </span>
        </div>

        {/* Action buttons */}
        <div
          style={{
            display: 'flex',
            gap: 4,
            marginTop: 8,
            position: 'relative',
          }}
        >
          <button
            onClick={(e) => { e.stopPropagation(); onPlay(item) }}
            style={{
              flex: 1,
              padding: '4px 0',
              backgroundColor: hovered ? 'rgba(245,158,11,0.1)' : '#f8fafc',
              border: `1px solid ${hovered ? '#f59e0b' : '#e2e8f0'}`,
              borderRadius: 6,
              color: hovered ? '#b45309' : '#475569',
              fontSize: 11,
              fontFamily: 'Inter, sans-serif',
              fontWeight: 500,
              cursor: 'pointer',
              transition: 'all 0.15s',
            }}
          >
            Open
          </button>
          <button
            onClick={(e) => { e.stopPropagation(); setShowConvert((v) => !v) }}
            title="Convert"
            style={{
              padding: '4px 8px',
              backgroundColor: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: 6,
              color: '#475569',
              fontSize: 11,
              cursor: 'pointer',
              transition: 'all 0.15s',
            }}
          >
            <svg width="11" height="11" viewBox="0 0 16 16" fill="none">
              <path d="M1 8a7 7 0 1 0 7-7" stroke="#475569" strokeWidth="1.5" strokeLinecap="round" />
              <path d="M1 1v7h7" stroke="#475569" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
          <button
            onClick={(e) => { e.stopPropagation(); onDelete(item.id) }}
            title="Remove from library"
            style={{
              padding: '4px 8px',
              backgroundColor: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: 6,
              color: '#94a3b8',
              fontSize: 11,
              cursor: 'pointer',
              transition: 'all 0.15s',
            }}
          >
            <svg width="11" height="11" viewBox="0 0 16 16" fill="none">
              <path d="M2 4h12M5 4V2h6v2M6 7v5M10 7v5M3 4l1 9h8l1-9" stroke="#94a3b8" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
          {showConvert && (
            <ConvertModal
              item={item}
              onDone={onConvertDone}
              onClose={() => setShowConvert(false)}
            />
          )}
        </div>
      </div>
    </div>
  )
}

export default function MediaLibraryPage() {
  const [items, setItems] = useState<MediaItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<MediaFilter>('')
  const [search, setSearch] = useState('')
  const [playing, setPlaying] = useState<MediaItem | null>(null)
  const [scanning, setScanning] = useState(false)
  const [lastJobId, setLastJobId] = useState<string | null>(null)

  const load = useCallback(() => {
    listMedia({ type: filter || undefined, search: search || undefined })
      .then((data) => {
        setItems(data)
        setLoading(false)
        setError(null)
      })
      .catch((err) => {
        setError(err instanceof AtlasApiError ? err.message : 'Failed to load media library')
        setLoading(false)
      })
  }, [filter, search])

  useEffect(() => {
    setLoading(true)
    load()
  }, [load])

  async function handleDelete(id: string) {
    try {
      await deleteMediaItem(id)
      setItems((prev) => prev.filter((i) => i.id !== id))
    } catch (err) {
      setError(err instanceof AtlasApiError ? err.message : 'Delete failed')
    }
  }

  async function handleScan() {
    setScanning(true)
    setError(null)
    try {
      const res = await scanMedia()
      setScanning(false)
      load()
      if (res.scanned === 0) setError('No new files found in download directory')
    } catch (err) {
      setScanning(false)
      setError(err instanceof AtlasApiError ? err.message : 'Scan failed')
    }
  }

  const subtitle = items.length === 0
    ? 'No media files indexed'
    : `${items.length} item${items.length === 1 ? '' : 's'}`

  return (
    <>
      <TopBar
        title="Media Library"
        subtitle={subtitle}
        onNewDownload={handleScan}
        searchQuery={search}
        onSearchChange={setSearch}
      />

      <main
        className="page-fade"
        style={{
          paddingTop: 64,
          paddingBottom: 60,
          paddingLeft: 24,
          paddingRight: 24,
          minHeight: '100vh',
          background: 'transparent',
        }}
      >
        {/* Filter tabs */}
        <div className="flex gap-2 mt-4 mb-4 flex-wrap items-center">
          {FILTER_TABS.map((tab) => (
            <button
              key={tab.value}
              onClick={() => setFilter(tab.value)}
              style={{
                padding: '5px 14px',
                borderRadius: 20,
                fontSize: 12,
                fontFamily: 'Inter, sans-serif',
                fontWeight: filter === tab.value ? 600 : 400,
                border: `1px solid ${filter === tab.value ? '#f59e0b' : '#e2e8f0'}`,
                backgroundColor: filter === tab.value ? 'rgba(245,158,11,0.08)' : '#ffffff',
                color: filter === tab.value ? '#b45309' : '#64748b',
                cursor: 'pointer',
                transition: 'all 0.15s',
              }}
            >
              {tab.label}
            </button>
          ))}

          <button
            onClick={handleScan}
            disabled={scanning}
            style={{
              marginLeft: 'auto',
              padding: '5px 14px',
              borderRadius: 20,
              fontSize: 12,
              fontFamily: 'Inter, sans-serif',
              fontWeight: 500,
              border: '1px solid #e2e8f0',
              backgroundColor: '#ffffff',
              color: '#475569',
              cursor: scanning ? 'not-allowed' : 'pointer',
              opacity: scanning ? 0.6 : 1,
            }}
          >
            {scanning ? 'Scanning...' : 'Scan Downloads'}
          </button>
        </div>

        {/* Job notification */}
        {lastJobId && (
          <div
            style={{
              backgroundColor: 'rgba(245,158,11,0.08)',
              border: '1px solid rgba(245,158,11,0.3)',
              borderRadius: 8,
              padding: '8px 12px',
              marginBottom: 12,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              fontSize: 12,
              color: '#b45309',
              fontFamily: 'Inter, sans-serif',
            }}
          >
            <span>Conversion queued (job: {lastJobId.slice(0, 8)}...)</span>
            <button
              onClick={() => setLastJobId(null)}
              style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#b45309', fontSize: 16 }}
            >
              &times;
            </button>
          </div>
        )}

        {/* Error banner */}
        {error && (
          <div
            style={{
              backgroundColor: 'rgba(254,202,202,0.3)',
              border: '1px solid #fecaca',
              borderRadius: 8,
              padding: '8px 12px',
              marginBottom: 12,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              fontSize: 12,
              color: '#991b1b',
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

        {/* Grid */}
        {loading ? (
          <TaskProgressOverlay visible status="Loading media library…" />
        ) : items.length === 0 ? (
          <MediaEmptyState onScan={handleScan} hasFilter={!!(filter || search)} />
        ) : (
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))',
              gap: 16,
            }}
          >
            {items.map((item) => (
              <MediaCard
                key={item.id}
                item={item}
                onPlay={setPlaying}
                onDelete={handleDelete}
                onConvertDone={(jobId) => setLastJobId(jobId)}
              />
            ))}
          </div>
        )}
      </main>

      <StatusBar downloads={[]} version="" />

      {playing && (
        <MediaPlayerModal item={playing} onClose={() => setPlaying(null)} />
      )}

      {/* Overlay shown while scanning the download directory */}
      <TaskProgressOverlay
        visible={scanning}
        status="Scanning downloads folder…"
        detail="Indexing media files in the background"
        fullscreen
      />
    </>
  )
}

function MediaEmptyState({
  onScan,
  hasFilter,
}: {
  onScan: () => void
  hasFilter: boolean
}) {
  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        paddingTop: 80,
        paddingBottom: 80,
        textAlign: 'center',
      }}
    >
      <svg width="80" height="80" viewBox="0 0 80 80" aria-hidden="true" style={{ marginBottom: 24 }}>
        <circle cx="40" cy="40" r="30" fill="none" stroke="#e2e8f0" strokeWidth="1.5" />
        <rect x="24" y="26" width="32" height="22" rx="3" fill="none" stroke="#e2e8f0" strokeWidth="1.5" />
        <path d="M34 37l10 5-10 5V37z" fill="#f59e0b" opacity="0.5" />
      </svg>
      <p
        style={{
          color: '#0f172a',
          fontFamily: 'Inter, sans-serif',
          fontWeight: 800,
          fontSize: 18,
          marginBottom: 6,
        }}
      >
        {hasFilter ? 'No matching media' : 'Media library is empty'}
      </p>
      <p style={{ color: '#94a3b8', fontSize: 14, marginBottom: 24 }}>
        {hasFilter
          ? 'Try adjusting the filter or search query'
          : 'Scan your downloads folder to index media files'}
      </p>
      {!hasFilter && (
        <button
          onClick={onScan}
          style={{
            padding: '8px 20px',
            backgroundColor: '#f59e0b',
            color: '#ffffff',
            border: 'none',
            borderRadius: 8,
            fontSize: 13,
            fontWeight: 600,
            cursor: 'pointer',
            fontFamily: 'Inter, sans-serif',
          }}
        >
          Scan Downloads
        </button>
      )}
    </div>
  )
}
